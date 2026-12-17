"""Private visual QA only. Convert previously obtained files, never publish this directory.
Run python review_cache.py INPUT OUTPUT. Input names = assetId or auditKey.
No network. Only bytes matching the audit snapshot are included.
"""
import json
import hashlib
import io
import sys
from pathlib import Path
from PIL import Image, ImageOps

def review(source, root):
    root=root.resolve()
    target=root/'review'
    target.mkdir(exist_ok=True,parents=True)
    records=json.loads(Path(__file__).with_name('asset-registry.json').read_text(encoding='utf-8'))['entries']
    pack={}
    for e in records:
        name=e.get('assetId') or e['auditKey']
        path=(source/name).resolve()
        if not path.is_relative_to(source.resolve()) or not path.is_file():
            continue
        data=path.read_bytes()
        if hashlib.sha256(data).hexdigest()!=e['sha256']:
            raise ValueError(f'Changed source {name}')
        with Image.open(io.BytesIO(data)) as original:
            if original.size!=(e['width'],e['height']) or max(original.size)>4096 or getattr(original,'n_frames',1)!=1:
                raise ValueError(name)
            image=ImageOps.exif_transpose(original).convert('RGBA')
            image.thumbnail((256,256),Image.Resampling.LANCZOS)
            buf=io.BytesIO()
            image.save(buf,'WEBP',lossless=True,method=4)
            digest=hashlib.sha256(buf.getvalue()).hexdigest()
            dest=target/(digest+'.webp')
            if not dest.exists() or dest.read_bytes()!=buf.getvalue():
                dest.write_bytes(buf.getvalue())
            pack[e['key']]=dict(path='review/'+dest.name,sourceSha256=e['sha256'],sha256=digest,width=image.width,height=image.height,rights='review-only')
    (root/'review.js').write_text('const privateReview='+json.dumps(pack,ensure_ascii=False)+';\n',encoding='utf-8')
    print(len(pack),'review references',len(set(v['sha256'] for v in pack.values())),'distinct WebPs')
if __name__=='__main__':
    review(Path(sys.argv[1]),Path(sys.argv[2]))
