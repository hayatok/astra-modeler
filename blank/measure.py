"""Paired scores for the fixed 3D character cameras. All numeric masks live in memory."""
from study import *
from PIL import Image
import numpy as np
from scipy import ndimage as ndi
import csv
def input_mask(rgb,t=240):
    labels,n=ndi.label(np.min(rgb,axis=2)<t)
    assert n>0
    mask=labels==np.argmax(np.bincount(labels.ravel())[1:])+1
    holes,count=ndi.label(~mask)
    tiny=np.bincount(holes.ravel())<64;tiny[0]=False
    tiny[np.unique(np.r_[holes[[0,-1],:].ravel(),holes[:,[0,-1]].ravel()])]=False
    return mask|tiny[holes]
def get_image(p):
    return np.asarray(Image.open(p).convert('RGBA'))
def on_white(rgba):
    rgb=rgba[:,:,:3].astype(float)
    return 255.+(rgb-255.)*(rgba[:,:,3:4]/255.)
def iou(a,b):
    total=np.count_nonzero(a|b)
    return np.count_nonzero(a&b)/total if total else 1.
def boundary(a,b):
    c=a&~ndi.binary_erosion(a);d=b&~ndi.binary_erosion(b)
    return float((ndi.distance_transform_edt(~c)[d].mean()+ndi.distance_transform_edt(~d)[c].mean())/2)
def edges(img):
    # sRGB luma, smooth derivative, bilinear non-maximum suppression.
    gray=np.asarray(img,dtype=np.float64)@np.asarray([.2126,.7152,.0722])
    gy,gx=np.gradient(ndi.gaussian_filter(gray,1.6))
    mag=np.hypot(gx,gy)
    y,x=np.nonzero(mag>=7.)
    yy=gy[y,x]/mag[y,x];xx=gx[y,x]/mag[y,x]
    a=ndi.map_coordinates(mag,[y+yy,x+xx],order=1,mode='nearest')
    b=ndi.map_coordinates(mag,[y-yy,x-xx],order=1,mode='nearest')
    out=np.zeros(mag.shape,bool);out[y,x]=(mag[y,x]>=a)&(mag[y,x]>b)
    return out
def score_edges(a,b,d):
    p=float((ndi.distance_transform_edt(~a)[b]<=d).mean()) if a.any() and b.any() else 0.
    r=float((ndi.distance_transform_edt(~b)[a]<=d).mean()) if a.any() and b.any() else 0.
    return dict(precision=p,recall=r,f1=2*p*r/(p+r) if p+r else 0.,reference_count=int(a.sum()),model_count=int(b.sum()))
def face_areas():
    eyes=np.zeros((1024,792),bool)
    mouth=np.zeros_like(eyes)
    eyes[318:450,997-744:1298-744]=True
    mouth[466:536,1094-744:1203-744]=True
    return {'upper':eyes,'mouth':mouth,'all':eyes|mouth}
def face_edges(im):
    out=edges(im)
    return {k:out&m for k,m in face_areas().items()}
def hands():
    mask=np.zeros((1024,400),bool)
    for start,end in [(32,94),(318,386)]:mask[428:520,start-10:end-10]=True
    return mask
def run():
    reference=get_image(ROOT/'public'/'reference.png')[:,:,:3]
    front=reference[:,10:410]
    side=reference[:,368:768]
    portrait=reference[:,744:1536]
    original={'front':front,'side':side}
    seg={t:{v:input_mask(rgb,t) for v,rgb in original.items()} for t in [230,240,245]}
    ef=face_edges(portrait)
    arms=hands()
    scores={}
    for i in F:
        for b in K:
            key=i+'_'+b
            p=model(i,b)
            if not p.exists():continue
            check_model(p)
            files=read(shot(i,b,'front').parent/'renders.json',{})
            if not all(v in files for v in ('front','side','portrait')):continue
            imgs={}
            for v in ['front','side','portrait']:
                f=shot(i,b,v)
                assert files[v]['blend']==sha(p) and files[v]['png']==sha(f) and files[v]['samples']==12 and files[v]['height']==1024
                imgs[v]=get_image(f)
            record={'file':sha(p),'branches':{}}
            for v in ['front','side']:
                target=seg[240][v]
                mask=imgs[v][:,:,3]>=128
                assert mask.shape==target.shape==(1024,400)
                record['branches'][v]=dict(iou=iou(target,mask),boundary_mean_px=boundary(target,mask),
                 touches_edge=bool(mask[[0,-1],:].any() or mask[:,[0,-1]].any()),
                 head_iou=iou(target[:180],mask[:180]),pixels=int(mask.sum()),
                 sensitivity={t:iou(seg[t][v],mask) for t in (230,240,245)})
                if v=='front':
                    record['hands']=iou(target&arms,mask&arms)
                    record['hands_by_side']=[iou((target&arms)[:,a:z],(mask&arms)[:,a:z]) for a,z in [(0,200),(200,400)]]
            record['body']=float(np.mean([x['iou'] for x in record['branches'].values()]))
            record['head']=float(np.mean([x['head_iou'] for x in record['branches'].values()]))
            color=on_white(imgs['portrait'])
            eb=face_edges(color)
            record['face']={k:{d:score_edges(ef[k],eb[k],d) for d in (4,8,12)} for k in ef}
            record['face_f1']=record['face']['all'][8]['f1']
            record['face_mae']=float(np.abs(color-portrait)[face_areas()['all']].mean())
            print(key,'face, body, hand, head',*[round(record[k]*100,3) for k in ('face_f1','body','hands','head')],flush=True)
            scores[key]=record
    write(R/'metrics.json',scores)
    with (R/'metrics.csv').open('w',newline='',encoding='utf-8') as output:
        w=csv.writer(output)
        w.writerow(['stage','method','face_f1','upper_f1','mouth_f1','face_f1_4px','face_f1_12px','face_mae','body_iou','front_iou','side_iou','hand_iou','head_iou'])
        for key,r in scores.items():
            f=r['face']
            w.writerow([*key.split('_'),r['face_f1'],f['upper'][8]['f1'],f['mouth'][8]['f1'],f['all'][4]['f1'],f['all'][12]['f1'],r['face_mae'],r['body'],r['branches']['front']['iou'],r['branches']['side']['iou'],r['hands'],r['head']])
if __name__=='__main__':run()
