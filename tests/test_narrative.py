import json
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'scripts'))
from narrative import inspect, screen
from creative import require_clear
from stage import digest,step
from timeline import build
import album
import craft
from review import WEIGHTS
import test_album
from preflight import check_plan


def fixture():
    cue=dict(cue='脚下绳子绷紧',learn={'绳':'紧'})
    return [
        dict(end=5,action='绳绷紧',kind='setup',world={'绳':'紧'},want='过桥',
             notice={'a':cue,'viewer':cue},expect=['能过去吗']),
        dict(end=10,action='拉绳',kind='attempt',who='a',uses={'绳':'紧'},because=1,
             motive='想放下桥',world={'桥':'半开'}),
        dict(end=15,action='桥放平',kind='payoff',because=2,plant=1,needs={'桥':'半开'},
             world={'桥':'放平'},answer=['能过去吗'])]


class Narrative(unittest.TestCase):
    def test_assumptions(self):
        for pos,change,reason in [
            (1,dict(uses={'绳':'松'}),'认知冲突'),(1,dict(uses={'门':'关'}),'未经观察'),
            (1,dict(because=3),'缺少前因'),(2,dict(plant=None),'回报没有铺垫'),
            (2,dict(needs={'桥':'断'}),'物理条件'),(2,dict(answer=[]),'悬念未回应'),
            (1,dict(challenge=dict(mode='help',test='绳',who='a')),'求助者'),
            (1,dict(challenge=dict(mode='guess',test='绳')),'判断题')]:
            events=fixture()
            events[pos].update(change)
            with self.subTest(reason),self.assertRaisesRegex(SystemExit,reason):
                require_clear(inspect(events,15),[])

    def test_believable_mistake(self):
        events=fixture()
        events[0]['notice']['a']=dict(cue='听见撞击',learn={'绳':'松'},misread='隔墙误听')
        events[1]['uses']={'绳':'松'}
        require_clear(inspect(events,15),[])
        del events[0]['notice']['a']['misread']
        with self.assertRaisesRegex(SystemExit,'误判'):
            require_clear(inspect(events,15),[])

    def test_wording_and_hold(self):
        events=fixture()
        events.insert(1,dict(end=9,kind='repeat',change='新增说法',action='又问'))
        events[2]['end']=14
        events[3]['because']=3
        r=inspect(events,15)
        self.assertEqual(r['changes'],[1,3,4])
        with self.assertRaisesRegex(SystemExit,'持续期待'):
            require_clear(r,[])
        require_clear(r,[{'from':0,'to':9,'evidence':'绳逐渐绷紧，听纤维声'}])

    def test_real_version_required(self):
        with tempfile.TemporaryDirectory() as tmp:
            p=Path(tmp)/'data'
            p.write_bytes(b'a')
            r=dict(sha256=digest(p),events=fixture())
            p.write_bytes(b'b')
            with self.assertRaisesRegex(SystemExit,'版本'):
                screen(p,r)


class Integration(unittest.TestCase):
    setUp=test_album.AlbumTest.setUp
    state=test_album.AlbumTest.state

    def test_legacy_production(self):
        self.production(1)

    def test_new_production(self):
        self.production(2)

    def production(self,version):
        with patch.object(sys,'argv',['album',str(self.root),'EP1','--init','--mode','auto']):
            album.main()
        state = self.state()
        if version == 1:
            state['album'].pop('language_mode')
            state['album'].update(words=['one','two','three'], sentence='Count with me!')
        else:
            self.plan.unlink()
            bank = patch.object(album, 'resources', return_value=dict(words=['one'], frames={'L1-36':[]}))
            bank.start()
            self.addCleanup(bank.stop)
        self.progress.write_text(json.dumps(dict(state,creative=version)))
        root=self.ep
        src=root/'s.json'
        src.write_text('one two three Count with me!')
        with self.assertRaisesRegex(SystemExit,'故事'):
            step(root,'review',src.rename(root/'x.md'))
        self.assertFalse(self.state()['pending'])
        ideas=[dict(mechanism=m,want='过桥',obstacle='高',mistake='拉错',reversal=m,payoff='到岸',
                    tradeoff='动作清楚') for m in '甲乙丙丁戊']
        profile=dict(want='到岸',habit='快',blindspot='急',prepare='蹲',surprise='愣',repair='跳')
        dev=dict(author='writer',silent='桥慢慢降',swap='独角',language='一起数',
                 choice='甲',ideas=ideas,cast={'a':profile},structure='尝试',ending='到岸',
                 references=[dict(name=k,at=0,end=2,mechanism='动作',difference='不同') for k in '甲乙'])
        data=dict(title='Demo',actors=['a'],scene='世界观/场景库/a.png',type='故事动画型',
                  idea='过桥',notes='过桥',direction=dict(initial={'桥':'竖'}),development=dev,beats=[])
        for i,e in enumerate(fixture()):
            before,after=['竖','动','半开','平'][i:i+2]
            direct=dict(goal='过桥',prepare='握绳',camera='中景',focus='桥',sound='响',
                        requires={'桥':before},sets={'桥':after})
            b=dict(action=e.pop('action'),end=e.pop('end'),direct=direct,flow=e,
                   reaction='惊讶',emotion='急',change=after)
            if i<2:
                e['speechNeed']='找人帮忙'
                b.update(actor='a',zh='数',en=['Count with me!','One, two, three!'][i])
            data['beats'].append(b)
        if version==2:
            data['language']=dict(words=['one'],frame='L1-36',sentence='Count with me!')
            data['beats'][-1]['end']=13
            profile.update(resistance='水流',swapLoss='独自承担',turn=2)
            for b in data['beats']:
                b['flow']['visualCue']=b['action']
            for r in dev['references']:
                r.update(function='尝试',keep='前后反差',cost='省去解释')
            dev.update(silentRead=dict(reviewer='cold',sha256=craft.action_hash(data),
                goal='过桥',obstacle='桥高',result='桥落下',unclear=[]),
                mix=dict(space='河边',movement='绳响',emotion='喘息',music='无',restraint='听水声'))
        for field,bad in [('ideas',ideas[:4]),('references',dev['references'][:1])]:
            src.write_text(json.dumps(dict(data,development=dict(dev,**{field:bad}))))
            with self.assertRaises(SystemExit):
                build(root,src,'draft')
        src.write_text(json.dumps(data))
        build(root,src,'draft')
        step(root,'review',src,root/'draft/创作方案.md')
        step(root,'qc','证据')
        if version == 2:
            self.assertEqual(self.state()['history'][-1]['language'],data['language'])
        design=root/'design.json'
        (root/'frame.png').write_bytes(b'local-test')
        design.write_text(json.dumps([dict(frames=['frame.png'],camera=['中景']*3,
            sightline='看桥',contact='握绳',continuity='站稳',risk='看不清',fallback='放大',soundCue='响')]))
        if version==2:
            units=json.loads(design.read_text())
            units[0]['acting']=[dict(eyes='绳子',landing=b['action'],response='后退') for b in data['beats']]
            design.write_text(json.dumps(units))
        build(root,src,'shots',design)
        if version==2:
            self.assertEqual(json.loads((root/'shots/01.json').read_text())['local_only']['usable_seconds'],13)
            self.assertIn('13–15秒，剪辑余量',(root/'shots/01.txt').read_text())
        step(root,'review',design,*(root/'shots').iterdir())
        step(root,'qc','证据')
        step(root,'authorize','1','1','test only')
        plan=root/'shots/01.json'
        check_plan(root,plan,True)
        src.write_text('{}')
        with self.assertRaisesRegex(SystemExit,'变化'):
            check_plan(root,plan,True)
        src.write_text(json.dumps(data))
        raw=root/'take.mp4'
        raw.write_bytes(b'mock-only')
        s=self.state()
        s['jobs']=[dict(part=1,file=raw.name)]
        self.progress.write_text(json.dumps(s))
        with self.assertRaisesRegex(SystemExit,'初看'):
            step(root,'review',raw)
        record=dict(events=fixture(),reviewer='reader',sha256=digest(raw),findings=[],
                    retell='桥落',prediction='桥会落',drop='中间慢',sound='绳响',contrast='受力')
        blind=root/'初看.json'
        compare=root/'对照.json'
        def bind():
            blind.write_text(json.dumps(record))
            compare.write_text(json.dumps(dict(blind=digest(blind),story=digest(src),
                sightline='桥',motive='过桥',payoff='落',interaction='无',sound='响',
                discrepancy='无',unresolved=[])))
        with patch('narrative.subprocess.check_output',return_value=b'15'):
            record['reviewer']='writer'
            bind()
            with self.assertRaisesRegex(SystemExit,'身份'):
                step(root,'review',raw,blind,compare)
            record['reviewer']='reader'
            record['events'][1]['uses']={'绳':'松'}
            bind()
            with self.assertRaisesRegex(SystemExit,'认知冲突'):
                step(root,'review',raw,blind,compare)
            record['events']=fixture()
            bind()
            if version==2:
                record['events'][-1]['visible']=dict(before=9,hit=11,after=12,cause='拉绳',
                    contact='碰岸',consequence='桥平',reaction='松手',clear=True)
                bind()
            step(root,'review',raw,blind,compare)
            step(root,'qc','看片')
            self.assertEqual(self.state()['phase'],4)
            film=root/'final.mp4'
            film.write_bytes(b'new-mock')
            clean=root/'clean.mp4'
            clean.write_bytes(b'clean-mock')
            caption=root/'cap.srt'
            caption.write_text('1\n00:00:00,000 --> 00:00:05,000\nCount with me!\n数\n\n2\n00:00:05,000 --> 00:00:10,000\nOne, two, three!\n三个\n')
            report=root/'成片检查.json'
            report.write_text(json.dumps(dict(video_sha256=digest(film),clean_sha256=digest(clean),
                srt_sha256=digest(caption),flags=[],lines=[1,2])))
            folder=root/'edit'
            folder.mkdir()
            blind=folder/'初看.json'
            compare=folder/'对照.json'
            record['sha256']=digest(film)
            bind()
            obs=folder/'观察.json'
            review={k:dict(at=2,evidence='动作',ok=True) for k in
                    'hook acting comedy cause camera interaction sound ending'.split()}
            review.update(sha256=digest(film),beats=fixture())
            obs.write_text(json.dumps(review))
            files=[film,clean,caption,report,obs,blind,compare]
            if version==2:
                silent=folder/'无声初看.json'
                silent.write_text(json.dumps(dict(dev['silentRead'],sha256=digest(clean),
                    moments=[dict(at=12,action='放桥',result='桥面水平')])))
                record['editorial']=dict(name='demo',sha256=digest(film),scores=dict.fromkeys(WEIGHTS,7),
                    evidence=[[2,list(WEIGHTS),'手拉绳']],issues=[],next='保留')
                record['mix']={k:dict(at=2,heard=k,purpose='注意绳子',clear=True)
                               for k in ('space','movement','emotion','music','speech')}
                bind()
                report_data=json.loads(compare.read_text())
                report_data.update(silent=digest(silent),lastAt=13,lastAction='松手',cutReason='动作结束',
                    payoffs=[dict(beat=3,event=3,moment=1,matches=True)],
                    benchmarks=[dict(name=k,refAt=1,at=3,observed='手抖',gap='表情小',decision='留全景',
                                     cost='难看清',benefit='能看见桥',status='intentional') for k in '甲乙'])
                compare.write_text(json.dumps(report_data))
                with self.assertRaisesRegex(SystemExit,'无声初看'):
                    step(root,'review',*files)
                files.append(silent)
            with patch('craft.quiet_intervals',return_value=[]):
                step(root,'review',*files)
                step(root,'qc','复核')
            with patch('opening.validate'):
                step(root,'review',film,clean,caption)
                with self.assertRaises(SystemExit):
                    step(root,'qc','禁止代确认')
                step(root,'rewind','1')
            self.assertEqual(self.state()['phase'],1)
            self.assertNotIn('authorization',self.state())
            self.assertTrue(self.state()['creative'])
