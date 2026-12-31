"""Small CPU CNNs for the polyhedral reader. Train NHWC and export NCHW to Windows ML."""
from pathlib import Path

import numpy as np

from export_onnx import field, fields, info, node, tensor


# Image side, input depth, inference batch, (kernel, stride, output channels).
# The final spatial kernel acts as a fully connected layer over the feature map.
ARCH = {
    "shape": (48, 2, 16, [(5,2,16), (4,2,32), (4,2,48), (4,1,192), (1,1,10)]),
    "refine": (48, 2, 16, [(5,2,16), (4,2,32), (4,2,48), (4,1,192), (1,1,10)]),
    "token": (32, 1, 32, [(5,2,16), (4,2,32), (3,1,48), (4,1,192), (1,1,26)]),
}


def patches(a, k, stride):
    # NHWC inside training so each dot product reads a contiguous row from BLAS.
    if k == 1:
        return a.reshape(-1,a.shape[-1])
    b=np.lib.stride_tricks.sliding_window_view(a,(k,k),axis=(1,2))[:,::stride,::stride]
    return np.ascontiguousarray(b.transpose(0,1,2,4,5,3)).reshape(-1,k*k*a.shape[-1])


class Layer:
    def __init__(self, rng, kernel, stride, depth, out, hidden):
        self.k=kernel
        self.s=stride
        self.hidden=hidden
        self.w=rng.normal(0,(2/(kernel*kernel*depth))**.5,(kernel*kernel*depth,out)).astype('f')
        self.b=np.zeros(out,'f')
        self.mean=np.zeros(out,'f')
        self.var=np.ones(out,'f')
        self.params=[self.w,self.b]
        if hidden:
            self.scale=np.ones(out,'f')
            self.params.append(self.scale)
        self.m=[np.zeros_like(p) for p in self.params]
        self.v=[np.zeros_like(p) for p in self.params]

    def folded(self):
        if not self.hidden:
            return self.w, self.b
        gain=self.scale / np.sqrt(self.var+1e-5)
        return self.w*gain, self.b-self.mean*gain

    def forward(self,a,train):
        side=(a.shape[1]-self.k)//self.s+1
        x=patches(a,self.k,self.s)
        if train:
            self.shape=a.shape
            self.x=x
            h=x @ self.w
            if self.hidden:
                mean=h.mean(axis=0)
                h-=mean
                var=(h*h).mean(axis=0)
                self.mean+=.04*(mean-self.mean)
                self.var+=.04*(var-self.var)
                self.inv=(var+1e-5)**-.5
                self.normal=h*self.inv
                h=self.normal*self.scale
            h+=self.b
        else:
            w,b=self.folded()
            h=x@w+b
        if self.hidden:
            if train:
                self.active=h>0
            np.maximum(h,0,out=h)
        return h.reshape(a.shape[0],side,side,-1)

    def grad(self,delta,need_input):
        delta=delta.reshape(-1,self.b.size)
        if self.hidden:
            delta=delta*self.active
        db=delta.sum(axis=0)
        if self.hidden:
            dg=(delta*self.normal).sum(axis=0)
            delta=(delta-(db+self.normal*dg)/np.float32(len(delta)))*(self.scale*self.inv)
        self.deriv=[self.x.T@delta,db]
        if self.hidden:
            self.deriv.append(dg)
        if not need_input:
            return
        dx=delta@self.w.T
        if self.k==1 or self.shape[1]==self.k:
            return dx.reshape(self.shape)
        n,h,w,d=self.shape
        span=(h-self.k)//self.s+1
        dx=dx.reshape(n,span,span,self.k,self.k,d)
        da=np.zeros(self.shape,'f')
        # Sum the gradients from all windows that include each input value.
        for y in range(self.k):
            for x in range(self.k):
                da[:,y:y+span*self.s:self.s,x:x+span*self.s:self.s]+=dx[:,:,:,y,x,:]
        return da

    def update(self,lr,t):
        # Adam with decoupled weight decay on convolution parameters only.
        factor=lr*np.sqrt(1-.999**t)/(1-.9**t)
        self.w*=1-.006*lr
        for p,g,m,v in zip(self.params,self.deriv,self.m,self.v):
            m*=.9
            m+=.1*g
            v*=.999
            v+=.001*g*g
            p-=factor*m/(np.sqrt(v)+1e-8)


class Model:
    def __init__(self,name,rng):
        self.name=name
        self.layers=[]
        self.side, self.depth, self.batch, self.arch=ARCH[name]
        d=self.depth
        side=self.side
        for i,(k,s,out) in enumerate(self.arch):
            self.layers.append(Layer(rng,k,s,d,out,i<len(self.arch)-1))
            side=(side-k)//s+1
            d=out
        assert side==1

    def forward(self,a,train=False):
        for layer in self.layers:
            a=layer.forward(a,train)
        return a[:,0,0,:]

    def fit_step(self,images,labels,loc,lr,step):
        y=self.forward(images,True)
        classes=y[:,:7] if self.name!="token" else y
        prob=np.exp(classes-classes.max(axis=1,keepdims=True))
        prob/=prob.sum(axis=1,keepdims=True)
        hits=prob.argmax(axis=1)==labels
        prob[np.arange(len(labels)),labels]-=1
        if loc is not None:
            residual=(y[:,7:]-loc).clip(-1.25,1.25)
            residual[labels==0]=0
            if self.name=="refine":
                prob=np.column_stack((.25*prob,1.15*residual))
            else:
                prob=np.column_stack((prob,.6*residual))
        delta=prob/np.float32(len(labels))
        for i in reversed(range(len(self.layers))):
            delta=self.layers[i].grad(delta,i>0)
        for layer in self.layers:
            layer.update(lr,step)
        return hits.mean()

    def onnx_bytes(self, spatial=None):
        ops, tensors=[],[]
        height, width = spatial or (self.side, self.side)
        h,w_out = height,width
        source="images"
        depth=self.depth
        for i,layer in enumerate(self.layers):
            w,b=layer.folded()
            k,s=layer.k,layer.s
            h,w_out=(h-k)//s+1,(w_out-k)//s+1
            w=w.reshape(k,k,depth,-1).transpose(3,2,0,1)
            depth=len(b)
            names=[f"kernel{i}",f"bias{i}"]
            tensors.extend([tensor(names[0],w),tensor(names[1],b)])
            out=f"conv{i}" if layer.hidden else "outputs"
            ops.append(node("Conv",[source]+names,out,kernel_shape=[k,k],strides=[s,s]))
            if layer.hidden:
                source=f"relu{i}"
                ops.append(node("Relu",[out],source))
        graph=(fields(1,ops)+field(2,self.name)+fields(5,tensors)
               +field(11,info("images",[self.batch,self.depth,height,width]))
               +field(12,info("outputs",[self.batch,depth,h,w_out])))
        model=field(1,7)+field(2,"DiceReader")+field(7,graph)+field(8,field(2,11))
        return model

    def export(self, prefix, inputs):
        prefix=Path(prefix)
        prefix.parent.mkdir(parents=True,exist_ok=True)
        prefix.with_suffix(".onnx").write_bytes(self.onnx_bytes())
        test=inputs[:self.batch]
        if len(test)!=self.batch:
            raise ValueError("Need a full evaluation batch")
        expected=self.forward(test)
        with prefix.with_suffix(".check").open("wb") as f:
            f.write(test.transpose(0,3,1,2).astype("<f4").tobytes())
            f.write(expected.astype("<f4").tobytes())
        if not np.isfinite(expected).all():
            raise ValueError("Unstable training")

    def state(self):
        return {f"l{i}_{name}":getattr(layer,name) for i,layer in enumerate(self.layers)
                for name in ("w","b","scale","mean","var") if hasattr(layer,name)}

    def save(self,path):
        np.savez(path,**self.state())

    def load(self,path):
        expected=self.state()
        with np.load(path,allow_pickle=False) as data:
            if set(data.files)!=set(expected) or len(data.files)!=len(expected):
                raise ValueError(f"Incomplete or unexpected checkpoint arrays in {path}")
            values={name:data[name] for name in expected}
        for name,dest in expected.items():
            v=values[name]
            if v.dtype!=dest.dtype or v.shape!=dest.shape or not np.isfinite(v).all():
                raise ValueError(f"{name} incompatible with architecture or nonfinite")
        for name,dest in expected.items():
            dest[:]=values[name]
