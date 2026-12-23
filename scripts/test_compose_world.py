#!/usr/bin/env python3
"""CPU-only regression: static World clone/removal, no publication or old writes."""
import json
import tempfile
import unittest
from pathlib import Path
import xml.etree.ElementTree as ET

from compose_world import compose, read, write, sha


def files(root):
    return {p.relative_to(root).as_posix(): sha(p) for p in root.rglob('*') if p.is_file()}


class ComposeTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.assets=Path(self.tmp.name)/'assets'
        for aid,kind in [('room-shell-001','background'),('mat-tile-001','object'),('desk-table-001','object')]:
            v=self.assets/aid/'versions/v1.0'
            u=v/'models/usd/asset.usda'; x=v/'models/mujoco/asset.xml'
            u.parent.mkdir(parents=True); x.parent.mkdir(parents=True)
            u.write_text('#usda 1.0\n( defaultPrim = "Root" )\ndef Xform "Root" {}\n')
            x.write_text('<mujoco><worldbody><body name="root"><geom type="box" size="0.1 0.1 0.1"/></body></worldbody></mujoco>')
            write(v/'manifest.json',dict(asset_id=aid,version='v1.0',kind=kind,physics=dict(body_type='static'),models=[dict(path=p.relative_to(v).as_posix(),sha256=sha(p)) for p in (u,x)]))
        self.base=self.assets/'source-world-001/versions/v1.0'
        u=self.base/'models/usd/world.usda'; x=self.base/'models/mujoco/world.xml'; e=self.base/'models/eden/world.yaml'
        for p in (u,x,e): p.parent.mkdir(parents=True)
        ids=['room-shell-001','mat-tile-001','desk-table-001']; poses=[[0,0,0],[0,0,.005],[0,.45,.025]]
        u.write_text('#usda 1.0\n'+ '\n'.join(f'@../../../../../{a}/versions/v1.0/models/usd/asset.usda@' for a in ids))
        x.write_text('<mujoco><asset>'+''.join(f'<model name="a{i}" file="../../../../../{a}/versions/v1.0/models/mujoco/asset.xml"/>' for i,a in enumerate(ids))+'</asset><worldbody>'+''.join(f'<body pos="{" ".join(map(str,pos))}"><attach model="a{i}" body="root"/></body>' for i,pos in enumerate(poses))+'</worldbody></mujoco>')
        write(e,dict(name='source',objects=[dict(asset_id=a,version='v1.0',asset=a+'@v1.0',name=f'instance_{i}',position=pos,yaw_deg=0,dynamic=False) for i,(a,pos) in enumerate(zip(ids,poses))]))
        write(self.base/'manifest.json',dict(asset_id='source-world-001',version='v1.0',kind='scene',models=[dict(path=p.relative_to(self.base).as_posix(),sha256=sha(p)) for p in (u,x,e)]))

    def test_remove_and_rebase(self):
        before=files(self.assets)
        v=compose(self.base,'open-world-001',['room-shell-001'],-.005,True,False)
        objs=read(v/'models/eden/world.yaml')['objects']
        self.assertEqual([o['position'] for o in objs],[[0,0,0],[0,.45,.02]])
        self.assertEqual({o['asset_id'] for o in objs},{'mat-tile-001','desk-table-001'})
        self.assertNotIn('room-shell-001',(v/'models/usd/world.usda').read_text())
        x=ET.parse(v/'models/mujoco/world.xml');self.assertEqual(len(x.findall('.//attach')),2)
        for el in x.findall('./asset/model'): self.assertTrue((v/'models/mujoco'/el.attrib['file']).is_file())
        m=read(v/'manifest.json');self.assertEqual(m['version_tag'],'candidate');self.assertEqual(m['validation'][1]['status'],'NOT_RUN')
        self.assertEqual({k:files(self.assets)[k] for k in before},before)
        hashes={p.relative_to(v).as_posix():sha(p) for p in v.rglob('*') if p.is_file() and p.name!='SHA256SUMS'}
        self.assertEqual(dict((line.split('  ')[1],line.split('  ')[0]) for line in (v/'SHA256SUMS').read_text().splitlines()),hashes)
        with self.assertRaises(ValueError): compose(self.base,'open-world-001',[],0,False,False)

    def test_reject_missing_removal_or_implicit_lighting(self):
        for removal,studio in [(['unknown-asset-001'],True),(['room-shell-001'],False)]:
            with self.assertRaises(ValueError): compose(self.base,'open-world-001',removal,0,studio,False)
            self.assertFalse((self.assets/'open-world-001').exists())

    def test_reject_tampered_input(self):
        p=self.assets/'mat-tile-001/versions/v1.0/models/mujoco/asset.xml';p.write_text(p.read_text()+'\n')
        with self.assertRaisesRegex(ValueError,'hash'): compose(self.base,'open-world-001',['room-shell-001'],0,True,False)
        self.assertFalse((self.assets/'open-world-001').exists())

    def test_reject_layout_drift(self):
        p=self.base/'models/eden/world.yaml'; d=read(p);d['objects'][1]['position'][0]=9;write(p,d)
        with self.assertRaisesRegex(ValueError,'hash'): compose(self.base,'open-world-001',['room-shell-001'],0,True,False)
        self.assertFalse((self.assets/'open-world-001').exists())


if __name__=='__main__': unittest.main()
