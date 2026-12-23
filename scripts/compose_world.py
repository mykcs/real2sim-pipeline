#!/usr/bin/env python3
"""Fast, deliberately bounded clone/edit of a static, reference-composed World.

Consumes the existing JSON-compatible Eden layout and MJCF attachments. Writes
an independent candidate bundle, never publishes or rewrites an input asset.
"""
from __future__ import annotations

import argparse
import copy
import hashlib
import json
import math
import os
import re
import tempfile
import xml.etree.ElementTree as ET
from pathlib import Path


def read(path):
    return json.loads(path.read_text(encoding='utf-8'))


def write(path, data):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def one(paths, what):
    paths = list(paths)
    if len(paths) != 1:
        raise ValueError(f'Expected exactly one {what}, found {len(paths)}')
    return paths[0]


def vec(values):
    if len(values) != 3 or any(not isinstance(x, (int, float)) or not math.isfinite(x) for x in values):
        raise ValueError('Expected three finite position values')
    return tuple(float(x) for x in values)


def rel(target, out):
    return os.path.relpath(target, out.parent).replace(os.sep, '/')


def yaw_quat(degrees):
    angle = math.radians(degrees) / 2
    return (math.cos(angle), 0, 0, math.sin(angle))


def same_quat(a, b):
    return len(a) == 4 and abs(sum(x*x for x in a)-1) < 1e-7 and abs(abs(sum(x*y for x, y in zip(a, b))) - 1) < 1e-7


def nums(values):
    return ' '.join(format(float(x), '.12g') for x in values)


def compose(base: Path, asset_id: str, remove: list[str], z_offset: float, studio: bool, preview: bool):
    base = base.resolve()
    assets = base.parents[2]
    if base.parent.name != 'versions' or not re.fullmatch(r'[a-z0-9]+(?:-[a-z0-9]+)+', asset_id):
        raise ValueError('Expected <assets>/<asset_id>/versions/<version> and a new kebab-case asset ID')
    if not math.isfinite(z_offset):
        raise ValueError('Z offset must be finite')
    final = assets / asset_id
    if final.exists():
        raise ValueError('New asset ID must not exist; existing versions are immutable')
    base_manifest = read(base / 'manifest.json')
    if base_manifest.get('kind') != 'scene':
        raise ValueError('Source must be a scene World')
    layout_path = one((base/'models/eden').glob('*.yaml'), 'JSON-compatible World YAML')
    layout = read(layout_path)
    base_xml = one((base/'models/mujoco').glob('*.xml'), 'source World MJCF')
    base_usd = one((base/'models/usd').glob('*.usda'), 'source World USDA')
    for path in (base_xml,base_usd,layout_path):
        entry=one((m for m in base_manifest['models'] if m['path']==path.relative_to(base).as_posix()), 'source manifest entry')
        if sha(path)!=entry['sha256']: raise ValueError('Source model hash mismatch')
    xml = ET.parse(base_xml).getroot()
    if any(el.tag not in ('compiler','option','asset','visual','worldbody') for el in xml):
        raise ValueError('Unsupported source World sections; explicit adapter needed')
    if xml.find('asset') is None or any(el.tag!='model' for el in xml.find('asset')):
        raise ValueError('Only model references are supported in source World assets')
    world = xml.find('worldbody')
    if world is None or any(el.tag not in ('body', 'light') for el in world):
        raise ValueError('Unsupported World: only direct static attach bodies and lights are supported')
    if not len(layout.get('objects', [])):
        raise ValueError('Missing World objects')
    source_models = {}
    for el in xml.findall('asset/model'):
        file=Path(el.attrib['file']); name=el.attrib['name']
        if file.is_absolute() or name in source_models: raise ValueError('Source model reference must be relative and unique')
        source_models[name]=(base_xml.parent/file).resolve()
    source_bodies = []
    for body in world.findall('body'):
        attach = body.find('attach')
        if attach is None or len(body) != 1:
            raise ValueError('Each source body must contain exactly one attach')
        source_bodies.append((source_models[attach.get('model')], vec([float(x) for x in body.get('pos','0 0 0').split()]),
                              [float(x) for x in body.get('quat','1 0 0 0').split()], attach.get('body')))
    used, names, seen_ids, retained = set(), set(), set(), []
    removed_background = False
    for obj in layout['objects']:
        aid, version, name = obj['asset_id'], obj['version'], obj['name']
        if not re.fullmatch(r'[a-z0-9]+(?:-[a-z0-9]+)+', aid) or not re.fullmatch(r'v\d+\.\d+(?:-[a-z0-9]+)?', version):
            raise ValueError('Invalid pinned asset identity')
        if not re.fullmatch(r'[A-Za-z_][A-Za-z0-9_]*', name) or name in names or obj.get('dynamic') is not False or obj.get('asset') != f'{aid}@{version}':
            raise ValueError('Only uniquely named, pinned static instances are supported')
        names.add(name); seen_ids.add(aid)
        child = assets/aid/'versions'/version
        m = read(child/'manifest.json')
        if m.get('asset_id') != aid or m.get('version') != version or m.get('kind') not in ('object','background') or m.get('physics',{}).get('body_type') != 'static':
            raise ValueError(f'Unsupported child asset: {aid}@{version}')
        pos = vec(obj['position']); yaw = float(obj.get('yaw_deg',0))
        if not math.isfinite(yaw): raise ValueError('Yaw must be finite')
        matches = [(i, b) for i,b in enumerate(source_bodies) if i not in used and b[0].is_relative_to(child.resolve()) and b[1] == pos and same_quat(b[2], yaw_quat(yaw))]
        i, (mj, _, _, attach_root) = one(matches, f'MJCF instance matching {name}')
        used.add(i)
        if not attach_root: raise ValueError('Missing attach root')
        usd_entry = one((e for e in m['models'] if e['path'].startswith('models/usd/') and e['path'].endswith('.usda')), f'USD mainline for {aid}')
        usd = (child/usd_entry['path']).resolve()
        mj_entry = one((e for e in m['models'] if (child/e['path']).resolve()==mj), f'MJCF manifest entry for {aid}')
        for path, entry in ((usd,usd_entry),(mj,mj_entry)):
            if not path.is_relative_to(child.resolve()) or sha(path) != entry['sha256']:
                raise ValueError(f'Input model hash or containment mismatch: {aid}')
        if f'@{rel(usd,base_usd)}@' not in base_usd.read_text():
            raise ValueError(f'USD source does not reference pinned model: {aid}')
        if aid in remove:
            removed_background |= m['kind']=='background'
            continue
        item = copy.deepcopy(obj); item['position'] = [pos[0], pos[1], round(pos[2]+z_offset,12)]
        retained.append((item, usd, mj, attach_root, m))
    if len(used) != len(source_bodies) or set(remove)-seen_ids or not retained:
        raise ValueError('Source layout/MJCF mismatch, missing removal target, or empty World')
    if (removed_background and not studio) or (studio and any(m['kind']=='background' for _,_,_,_,m in retained)):
        raise ValueError('Removal of a background requires explicit --studio-lighting; do not combine studio with retained background lights')
    with tempfile.TemporaryDirectory(prefix='.compose-', dir=assets) as temp:
        # Stage at the same relative depth as the final asset: no extra parent level.
        stage = Path(temp)
        ver = stage/'versions/v1.0'; ver.mkdir(parents=True)
        u = ver/'models/usd/world.usda'; x = ver/'models/mujoco/world.xml'; e = ver/'models/eden/world.yaml'
        for p in (u,x,e): p.parent.mkdir(parents=True,exist_ok=True)
        lines=['#usda 1.0','(', '    defaultPrim = "World"','    metersPerUnit = 1','    upAxis = "Z"',')','def Xform "World"','{']
        mjroot=ET.Element('mujoco',model=asset_id.replace('-','_'))
        for tag in ('compiler','option'):
            if xml.find(tag) is not None: mjroot.append(copy.deepcopy(xml.find(tag)))
        vis=ET.SubElement(mjroot,'visual'); ET.SubElement(vis,'global',offwidth='960',offheight='720')
        mjassets=ET.SubElement(mjroot,'asset'); mjworld=ET.SubElement(mjroot,'worldbody')
        if studio:
            lines+=['    def DistantLight "StudioKey" {','        float inputs:intensity = 1000','    }','    def DomeLight "StudioFill" {','        float inputs:intensity = 200','    }']
            ET.SubElement(mjworld,'light',name='StudioKey',dir='0 0.45 -0.89',pos='0 -2 4',directional='true',diffuse='0.55 0.55 0.55',ambient='0.15 0.15 0.15')
            ET.SubElement(mjworld,'light',name='StudioFill',dir='-0.5 -0.5 -0.7',pos='2 2 3',directional='true',diffuse='0.35 0.35 0.35',ambient='0.10 0.10 0.10',castshadow='false')
        else:
            for light in world.findall('light'):
                light=copy.deepcopy(light)
                if 'pos' in light.attrib:
                    px,py,pz=vec([float(v) for v in light.get('pos').split()]);light.set('pos',nums((px,py,pz+z_offset)))
                mjworld.append(light)
        mapping={}
        for item,usd,mj,attach_root,_ in retained:
            name=item['name']; pos=item['position']; yaw=item.get('yaw_deg',0)
            lines += [f'    def Xform "{name}" (',f'        prepend references = @{rel(usd,u)}@','    )','    {',f'        double3 xformOp:translate = ({", ".join(map(str,pos))})',f'        float xformOp:rotateZ = {yaw}', '        uniform token[] xformOpOrder = ["xformOp:translate", "xformOp:rotateZ"]','    }']
            if mj not in mapping:
                mapping[mj]=f'asset_{len(mapping)}';ET.SubElement(mjassets,'model',name=mapping[mj],file=rel(mj,x))
            body=ET.SubElement(mjworld,'body',name=name+'_instance',pos=nums(pos),quat=nums(yaw_quat(yaw)))
            ET.SubElement(body,'attach',model=mapping[mj],body=attach_root,prefix=name+'_')
        u.write_text('\n'.join(lines+['}'])+'\n');ET.indent(mjroot);ET.ElementTree(mjroot).write(x,encoding='utf-8',xml_declaration=True)
        layout.update(name=asset_id.replace('-','_')+'_v10',objects=[i for i,*_ in retained]);write(e,layout)
        validations=[{'test_id':'static_layout','status':'PASS','observed':f'{len(retained)} pinned static instances; source MJCF transforms and input model hashes verified.'}, {'test_id':'dual_engine_physics','status':'NOT_RUN','observed':'Candidate; native physics gates required before stable.'},{'test_id':'isaac_native_render','status':'NOT_RUN','observed':'Native Isaac visual validation pending.'}]
        if preview:
            import mujoco
            import numpy as np
            from r2s_kit.exporters import write_png_rgb
            model=mujoco.MjModel.from_xml_path(str(x));data=mujoco.MjData(model);mujoco.mj_forward(model,data)
            renderer=mujoco.Renderer(model,height=720,width=960)
            try:
                for name,az,el in [('overview',135,-48),('top',90,-89)]:
                    cam=mujoco.MjvCamera();cam.type=mujoco.mjtCamera.mjCAMERA_FREE;cam.lookat[:]=model.stat.center;cam.distance=max(1,float(model.stat.extent)*1.6);cam.azimuth=az;cam.elevation=el
                    renderer.update_scene(data,camera=cam);im=renderer.render();write_png_rgb(ver/f'renders/mujoco_{name}_raw.png',im)
                    if mujoco.__version__ == '4.2.0':
                        a=im/255;display=np.where(a<=.0031308,12.92*a,1.055*a**(1/2.4)-.055);im=np.rint(np.clip(display,0,1)*255).astype('uint8')
                    write_png_rgb(ver/f'preview/mujoco_{name}.png',im)
            finally: renderer.close()
            validations.append({'test_id':'mujoco_preview','status':'PASS','observed':f'MuJoCo {mujoco.__version__}: native compiled preview, {int(sum((model.geom_contype!=0)|(model.geom_conaffinity!=0)))} collision-enabled geoms; visual load only.'})
        limitations=['Synthetic arrangement using pinned references; not a new physical measurement.', 'No support geometry outside referenced assets is added. No robot or task success is implied.', 'Candidate only; no new native dual-engine physics result or platform witness.', 'Native MuJoCo 4.2.0 display uses standard linear-to-sRGB transfer; other versions retain raw display.']
        mods=[dict(engine=engine,format=fmt,path=str(p.relative_to(ver)),dependencies=[],bytes=p.stat().st_size,sha256=sha(p)) for p,engine,fmt in [(u,'isaac_sim_static_composed_scene','usda_ascii'),(x,'mujoco_static_composed_scene','mjcf_xml'),(e,'eden_world','yaml')]]
        manifest=dict(schema_version='1.0',asset_id=asset_id,version='v1.0',status='candidate',version_tag='candidate',kind='scene',label=asset_id,aliases=[],source_class='imagination',evidence_refs=[],dimensions=[dict(name='world_origin_shift_z',axis='z',value_m=z_offset,kind='assumed',uncertainty_m=None,ref='Explicit composition design offset, not physical measurement')],geometry=dict(grade='UNKNOWN',method='Pinned zero-copy static asset composition',coordinate_frame='Z-up; meters',units='meter',up_axis='Z',origin='Inherited XY; explicit Z offset'),physics=dict(grade='UNKNOWN',body_type='static',friction=None,restitution=None,collision_representation='Inherited from child models; no new native physics test'),models=mods,validation=validations,known_limitations=limitations,provenance=dict(note='Existing static World clone; no remodelling',source_world=f'{base_manifest["asset_id"]}@{base_manifest["version"]}'),upstream_version=None,change_summary='New candidate composition; inherited assets unchanged',license_or_rights=base_manifest.get('license_or_rights',{}))
        write(ver/'source/compose_inputs.json',dict(source_world=manifest['provenance']['source_world'],removed_asset_ids=remove,z_offset_m=z_offset,studio_lighting=studio,source_model_sha256={str(p.relative_to(base)):sha(p) for p in (base_xml,base_usd,layout_path)},dependency_manifest_sha256={f'{item["asset_id"]}@{item["version"]}':sha(assets/item['asset_id']/'versions'/item['version']/'manifest.json') for item,*_ in retained}))
        write(ver/'manifest.json',manifest)
        (ver/'README.md').write_text(f'# {asset_id} v1.0 candidate\n\n{len(retained)} pinned static instances. No geometry is copied. Z offset {z_offset} m is a design choice.\n\nUSD: `models/usd/world.usda`; MuJoCo: `models/mujoco/world.xml`; Eden: `models/eden/world.yaml`; `manifest.json`; `SHA256SUMS`.\n\n'+ '\n'.join('- '+v['test_id']+': '+v['status'] for v in validations)+'\n\n'+'\n'.join('- '+v for v in limitations)+'\n')
        (ver/'SHA256SUMS').write_text(''.join(f'{sha(p)}  {p.relative_to(ver).as_posix()}\n' for p in sorted(ver.rglob('*')) if p.is_file()))
        write(stage/'asset.json',dict(schema_version='1.0',asset_id=asset_id,label=asset_id,kind='scene',status='candidate',version_tag='candidate',source_class='imagination',recommended_version='v1.0',recommended_version_tag='candidate',versions=[dict(version='v1.0',status='candidate',version_tag='candidate',path='versions/v1.0/manifest.json')]))
        # Rename within the same assets directory; no partial output or overwrite.
        if final.exists(): raise ValueError('Output ID appeared during composition')
        stage.rename(final)
    return final/'versions/v1.0'


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--from-dir',type=Path,required=True);p.add_argument('--id',required=True);p.add_argument('--remove',action='append',default=[]);p.add_argument('--z-offset',type=float,default=0);p.add_argument('--studio-lighting',action='store_true');p.add_argument('--preview',action='store_true')
    a=p.parse_args()
    try: print(compose(a.from_dir,a.id,a.remove,a.z_offset,a.studio_lighting,a.preview))
    except (ValueError,OSError,KeyError,TypeError) as exc: p.exit(1,f'Compose rejected: {exc}\n')


if __name__=='__main__': main()
