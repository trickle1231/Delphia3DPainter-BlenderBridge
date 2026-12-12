import sys, json, hashlib, tempfile, io
from pathlib import Path
from types import SimpleNamespace
import bpy
sys.path.insert(0, str(Path(__file__).parents[1]))
import delphia_clip
from delphia_clip import dialogs
from delphia_clip import textures
delphia_clip.register()
material=bpy.data.materials.new('Bridge Review')
material.use_nodes=True
shader=next(n for n in material.node_tree.nodes if n.type=='BSDF_PRINCIPLED')
with tempfile.TemporaryDirectory(prefix='DelphiaTextures-') as folder:
    image=bpy.data.images.new('source',width=4,height=4)
    image.filepath_raw=str(Path(folder)/'0.png'); image.file_format='PNG'; image.save()
    info={'file':'0.png','sha256':hashlib.sha256(Path(image.filepath_raw).read_bytes()).hexdigest()}
    payload=dialogs.PREFIX+json.dumps({'version':1,'directory':folder,'materials':[{'name':material.name,'id':'','channels':{'albedo':info}}]})
    row=SimpleNamespace(material=material,channel='albedo',source_index=0,texture='test')
    reports=[]
    fake=SimpleNamespace(rows=[row],payload=payload,remove_replaced=False,report=lambda *args: reports.append(args))
    original=dialogs.remember_mapping
    def fail(*args): raise RuntimeError('injected post-apply failure')
    dialogs.remember_mapping=fail
    try:
        result=dialogs.DELPHIA_OT_mapping.execute(fake,bpy.context)
        assert result=={'FINISHED'} and shader.inputs['Base Color'].is_linked
        assert any('WARNING' in levels for levels, _ in reports)
        print('POST_APPLY_FAILURE_REPORTED_AS_SUCCESS_WITH_WARNING')
    finally:
        dialogs.remember_mapping=original
    original_cleanup=dialogs.remove_replaced_packed
    dialogs.remove_replaced_packed=fail
    fake.remove_replaced=True
    reports.clear()
    try:
        result=dialogs.DELPHIA_OT_mapping.execute(fake,bpy.context)
        assert result=={'FINISHED'} and shader.inputs['Base Color'].is_linked
        assert any('WARNING' in levels for levels, _ in reports)
        print('CLEANUP_FAILURE_REPORTED_AS_SUCCESS_WITH_WARNING')
    finally:
        dialogs.remove_replaced_packed=original_cleanup
    original_open=Path.open
    original_limit=textures.MAX_IMAGE_BYTES
    limit=Path(folder, '0.png').stat().st_size+5
    observed=[]
    class GrowingFile(io.BytesIO):
        def read(self, size=-1):
            observed.append(size)
            return super().read(size)
    def open_growing(path, mode='r', *args, **kwargs):
        if path == Path(folder, '0.png') and mode == 'rb':
            return GrowingFile(b'x'*(limit+1))
        return original_open(path,mode,*args,**kwargs)
    textures.MAX_IMAGE_BYTES=limit
    Path.open=open_growing
    try:
        try:
            textures.apply_textures(payload, [])
            raise AssertionError('growing file accepted')
        except ValueError as exc:
            assert 'memory safety limit' in str(exc) and observed==[limit+1]
        print('GROWING_FILE_REJECTED_WITH_BOUNDED_READ')
    finally:
        textures.MAX_IMAGE_BYTES=original_limit
        Path.open=original_open
delphia_clip.unregister()
