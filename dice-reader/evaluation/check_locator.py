"""Verify actual Windows RGB samples and dense WinML logits against the NumPy checkpoint."""
import argparse
from pathlib import Path
import subprocess
import sys
import tempfile

import numpy as np
from PIL import Image

PROJECT = Path(__file__).resolve().parents[1]
sys.path.insert(0,str(PROJECT/"learning"))
from train_locator import Locator


def sample(image,w,h):
    def axis(n,m):
        step=max(1,min(5,n//m))
        return ((np.arange(m)[:,None]+(np.arange(step)+.5)/step)*n/m).astype(int)
    ys,xs=axis(image.shape[0],h),axis(image.shape[1],w)
    total=np.zeros((h,w,3),np.int32)
    for j in ys.T:
        for i in xs.T:
            total+=image[j[:,None],i]
    return total//(ys.shape[1]*xs.shape[1])


def pixels(path):
    with Image.open(path) as src:
        frame=np.asarray(src.convert("RGB"))
    h,w=frame.shape[:2]
    result=np.full((384,640,3),-1,dtype='f')
    for x,y,m,n in [(32,32,344,320),(440,32,168,144),(440,240,104,112)]:
        scale=min(m/w,n/h)
        u,v=max(1,round(w*scale)),max(1,round(h*scale))
        i,j=x+(m-u)//2,y+(n-v)//2
        result[j:j+v,i:i+u]=sample(frame,u,v)/128-1
    return result[None]


def main():
    cli=argparse.ArgumentParser(description=__doc__)
    cli.add_argument("checkpoint",type=Path)
    cli.add_argument("images",nargs="+",type=Path)
    cli.add_argument("--runner",type=Path,default=PROJECT/"out/evaluations/capture/CaptureChecks.exe")
    args=cli.parse_args()
    with np.load(args.checkpoint,allow_pickle=False) as state:
        model=Locator(np.random.default_rng(0),near=len(state["l5_b"])==7)
    model.load(args.checkpoint)
    if args.checkpoint.with_suffix(".onnx").read_bytes()!=model.onnx_bytes(spatial=(384,640)):
        raise ValueError("ONNX weights do not match the selected checkpoint")
    with tempfile.TemporaryDirectory() as tmp:
        for i,path in enumerate(args.images):
            raw=Path(tmp)/f"{i}.bin"
            subprocess.run([args.runner,"--locator-parity",args.checkpoint.with_suffix(".onnx"),path,raw],check=True)
            data=np.fromfile(raw,dtype="<f4")
            x=pixels(path)
            np.testing.assert_array_equal(data[:x.size],x.transpose(0,3,1,2).ravel())
            expected=model.dense(x).transpose(0,3,1,2).ravel()
            error=np.abs(data[x.size:]-expected).max()
            print(path.name,"peak logit error",error)
            if not np.isfinite(error) or error>.002:
                raise ValueError("Locator logits differ")


if __name__=="__main__":
    main()
