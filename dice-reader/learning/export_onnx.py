"""Minimal ONNX serializer for the four fixed Conv layers from train_d6_marks."""
import argparse
from pathlib import Path
import numpy as np


def varint(n):
    out = bytearray()
    while n >= 128:
        out.append(n % 128 + 128)
        n >>= 7
    out.append(n)
    return bytes(out)


def field(tag, data):
    if isinstance(data, int):
        return varint(tag*8)+varint(data)
    if isinstance(data, str):
        data=data.encode()
    return varint(tag*8+2)+varint(len(data))+data


def fields(tag, values):
    return b"".join(field(tag,v) for v in values)


def tensor(name, data):
    return (fields(1,list(data.shape))+field(2,1)+field(8,name)
            +field(9,data.astype("<f4").tobytes()))


def info(name, shape):
    dims = fields(1,[field(1,n) for n in shape])
    return field(1,name)+field(2,field(1,field(1,1)+field(2,dims)))


def node(op, inputs, output, **attrs):
    attributes=[field(1,key)+fields(8,vals)+field(20,7) for key,vals in attrs.items()]
    return fields(1,inputs)+field(2,output)+field(4,op)+fields(5,attributes)


def export(path,output_dir=None):
    weights = np.load(path,allow_pickle=False)
    layers, tensors = [], []
    source = "patches"
    for i,(width,channels,stride) in enumerate([(5,1,2),(4,12,2),(4,24,1),(1,96,1)]):
        kernel = weights[f"arr_{2*i}"].reshape(width,width,channels,-1).transpose(3,2,0,1)
        w,b = f"w{i}", f"b{i}"
        tensors.extend([tensor(w,kernel),tensor(b,weights[f"arr_{2*i+1}"])])
        out = "logits" if i==3 else f"conv{i}"
        layers.append(node("Conv",[source,w,b],out,kernel_shape=[width,width],strides=[stride,stride]))
        if i<3:
            source=f"active{i}"
            layers.append(node("Relu",[out],source))
    graph = (fields(1,layers)+field(2,"marks")+fields(5,tensors)
             +field(11,info("patches",[64,1,24,24]))+field(12,info("logits",[64,7,1,1])))
    model=field(1,7)+field(2,"DiceReader")+field(7,graph)+field(8,field(2,11))
    if output_dir is not None:
        output_dir.mkdir(parents=True,exist_ok=True)
        path=output_dir/path.name
    path.with_suffix(".onnx").write_bytes(model)
    with path.with_suffix(".check").open("wb") as f:
        for key in ["inputs","expected"]:
            f.write(weights[key].astype("<f4").tobytes())


if __name__ == "__main__":
    cli=argparse.ArgumentParser()
    cli.add_argument("path",type=Path)
    cli.add_argument("--output-dir",type=Path,help="Stage exported model pairs in this directory")
    args=cli.parse_args()
    for src in (args.path.glob("*.npz") if args.path.is_dir() else [args.path]):
        export(src,args.output_dir)
