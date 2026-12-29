"""Offline English transcript, verbatim sample leakage and cast comparison."""
import difflib
import re
from pathlib import Path

import numpy as np

from repair import run
from stage import check
from sync_check import align

HZ = 16000


def decode(path):
    return np.frombuffer(run('-i', path, '-vn', '-ar', HZ, '-ac', 1, '-f', 'f32le', '-'),
                         dtype='<f4')


def words(text):
    return re.findall("[a-z0-9]+(?:'[a-z]+)?", text.lower().replace('’', "'"))


def discrepancies(expected, heard):
    a, b = words(expected), words(heard)
    diff = difflib.SequenceMatcher(None, a, b, autojunk=False)
    return [dict(kind=tag, expected=' '.join(a[i:j]), heard=' '.join(b[k:l]), index=i)
            for tag,i,j,k,l in diff.get_opcodes() if tag!='equal']


def samples(audio, reference):
    """Locate copied audio, even when only a portion of a long sample was used."""
    width = HZ//2
    spans = []
    for i in range(0, len(reference)-width+1, width):
        chunk = reference[i:i+width]
        if np.std(chunk)<.006 or len(audio)<width:
            continue
        pos, score = align(audio, chunk, 0, len(audio))
        if score<.78:
            continue
        if spans and abs(pos-spans[-1][1])<HZ*.02 and i==spans[-1][3]:
            spans[-1][1] = pos+width
            spans[-1][3] = i+width
        else:
            spans.append([pos,pos+width,i,i+width])
    return [[round(v/HZ,3) for v in row] for row in spans if row[1]-row[0]>=HZ]


class Voices:
    def __init__(self, model, references):
        import onnxruntime as ort
        self.net = ort.InferenceSession(str(model), providers=['CPUExecutionProvider'])
        self.refs = {name:self.embedding(x) for name,x in references.items()}

    def embedding(self, audio):
        import kaldi_native_fbank as knf
        opt = knf.FbankOptions()
        opt.frame_opts.dither = 0.
        opt.mel_opts.num_bins = 80
        bank = knf.OnlineFbank(opt)
        bank.accept_waveform(HZ, list(audio))
        check(bank.num_frames_ready>=20, '音频太短，需另行听检')
        x = np.stack([bank.get_frame(i) for i in range(bank.num_frames_ready)])
        x -= x.mean(axis=0)
        vector = self.net.run(None, {self.net.get_inputs()[0].name:x[None]})[0].flatten()
        check(np.linalg.norm(vector)>0, '无有效音色特征')
        return vector/np.linalg.norm(vector)

    def scores(self, audio):
        v = self.embedding(audio)
        return {k:round(float(v @ ref),3) for k,ref in self.refs.items()}


def voice_warning(scores, expected):
    other = max((s for k,s in scores.items() if k!=expected),default=-1)
    return scores[expected]<.2 or scores[expected]-other<.08


class Transcriber:
    def __init__(self, path):
        from faster_whisper import WhisperModel
        check(Path(path).is_dir(), '请指定本地 Whisper 模型目录')
        self.model = WhisperModel(str(path), device='cpu', compute_type='int8',
                                  cpu_threads=6, local_files_only=True)

    def __call__(self, audio):
        segments,_ = self.model.transcribe(audio, language='en', word_timestamps=True,
                                           condition_on_previous_text=False,beam_size=4)
        return [dict(text=w.word.strip(), start=round(w.start,3), end=round(w.end,3),
                     confidence=round(w.probability,3)) for seg in segments for w in seg.words]


def matches(expected, transcript, standalone=False):
    """Find exact contiguous phrases and rank the alternatives by speech confidence."""
    target = words(expected)
    tokens = [(token,w) for w in transcript for token in words(w['text'])]
    results = []
    for i in range(len(tokens)-len(target)+1):
        group=tokens[i:i+len(target)]
        if not target or [t for t,_ in group]!=target:
            continue
        if standalone:
            following=i+len(group)
            if i and tokens[i-1][1]['text'][-1:] not in '.?!' and group[0][1]['start']-tokens[i-1][1]['end']<.18:
                continue
            if following<len(tokens) and group[-1][1]['text'][-1:] not in '.?!' and tokens[following][1]['start']-group[-1][1]['end']<.18:
                continue
        if any(n[1]['start']-p[1]['end']>.55 for p,n in zip(group,group[1:])):
            continue
        results.append(dict(start=group[0][1]['start'],end=group[-1][1]['end'],
                            confidence=round(min(w['confidence'] for _,w in group),3)))
    return sorted(results,key=lambda x:-x['confidence'])


def subtract(audio, references, hits):
    """Conservative audition only. Attenuate matching spectra, retaining mixed speech."""
    result=audio.astype(np.float64).copy()
    for actor,spans in hits.items():
        ref=references[actor]
        for start,end,source,_ in spans:
            offset=round((start-source)*HZ)
            i=max(0,offset,round(start*HZ)-HZ//2)
            j=min(len(audio),len(ref)+offset,round(end*HZ)+HZ//2)
            chunk=ref[round(source*HZ):round(source*HZ)+HZ]
            lag,score=align(result,chunk,round(start*HZ),HZ//50)
            if score<.7:
                continue
            offset+=lag
            i=max(i,offset)
            j=min(j,len(ref)+offset)
            x=ref[i-offset:j-offset].astype(np.float64)
            y=result[i:j]
            # Suppress time-frequency bins dominated by the reference. Keep
            # independent sounds even when they overlap a reference phrase.
            block,hop=512,128
            window=np.sqrt(np.hanning(block))
            positions=np.arange(0,len(x)-block+1,hop)
            def spectra(signal):
                frames=np.lib.stride_tricks.sliding_window_view(signal,block)[::hop]
                return np.fft.rfft(frames*window)
            X,Y=spectra(x),spectra(y)
            gain=np.clip(np.real(np.vdot(X,Y))/max(np.linalg.norm(X)**2,1e-12),0,3)
            remainder=Y-gain*X
            power=np.abs(remainder)**2
            mask=power/(power+gain**2*np.abs(X)**2*3+1e-9)
            cleaned=np.fft.irfft(remainder*mask)*window
            sums=np.zeros_like(y)
            weights=np.zeros_like(y)
            for n,frame in zip(positions,cleaned):
                sums[n:n+block]+=frame
                weights[n:n+block]+=window**2
            blend=np.minimum(1.,weights)
            y[:]=y*(1-blend)+sums/np.maximum(1.,weights)
    return np.clip(result,-1,1).astype(np.float32)
