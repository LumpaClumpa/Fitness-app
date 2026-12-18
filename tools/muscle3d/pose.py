import numpy as np,sys
P=np.load('P.npy').astype(np.float64); I=np.load('I.npy').reshape(-1,3)
ang=np.radians(float(sys.argv[1]) if len(sys.argv)>1 else 68)
J=np.array([0.29,0.0,1.625]); x0,x1=float(sys.argv[2]) if len(sys.argv)>2 else 0.22, float(sys.argv[3]) if len(sys.argv)>3 else 0.40
Q=P.copy()
for side in (1,-1):
    m=P[:,0]*side>0
    ax=np.abs(P[:,0]); t=np.clip((ax-x0)/(x1-x0),0,1); w=t*t*(3-2*t)
    # also only above armpit-ish so torso below isn't pulled
    w=w*(P[:,2]>1.2)
    a=-ang*side  # rotate arm downward around y axis
    c,s=np.cos(a),np.sin(a)
    Jx=J*np.array([side,1,1])
    d=P-Jx
    rx=c*d[:,0]-s*d[:,2]; rz=s*d[:,0]+c*d[:,2]
    R=np.stack([rx,d[:,1],rz],1)+Jx
    # blend by rotating partially (slerp-ish: rotate by w*ang) to avoid collapse
    aw=a*w; cw,sw=np.cos(aw),np.sin(aw)
    rx=cw*d[:,0]-sw*d[:,2]; rz=sw*d[:,0]+cw*d[:,2]
    R=np.stack([rx,d[:,1],rz],1)+Jx
    Q[m]=R[m]
# a light Taubin smoothing removes the zigzag stitches in the sculpt without shrinking the muscles
_key=np.round(Q*1e5).astype(np.int64); _,_inv=np.unique(_key,axis=0,return_inverse=True); _inv=_inv.ravel()
_U=np.zeros((_inv.max()+1,3)); np.add.at(_U,_inv,Q); _U/=np.bincount(_inv)[:,None]
_F=_inv[I]; _E=np.concatenate([_F[:,[0,1]],_F[:,[1,2]],_F[:,[2,0]]]); _E=np.unique(np.concatenate([_E,_E[:,::-1]]),axis=0)
_d=np.bincount(_E[:,0],minlength=len(_U))[:,None]
for _ in range(int(sys.argv[4]) if len(sys.argv)>4 else 6):
    for lam in (0.5,-0.53):
        S=np.zeros_like(_U); np.add.at(S,_E[:,0],_U[_E[:,1]]); _U=_U+lam*(S/np.maximum(_d,1)-_U)
Q=_U[_inv]
# normals
fn=np.cross(Q[I[:,1]]-Q[I[:,0]],Q[I[:,2]]-Q[I[:,0]])
N=np.zeros_like(Q)
for k in range(3): np.add.at(N,I[:,k],fn)
# merge normals of coincident vertices
key=np.round(Q*1e5).astype(np.int64); _,inv=np.unique(key,axis=0,return_inverse=True); inv=inv.ravel()
S=np.zeros((inv.max()+1,3)); np.add.at(S,inv,N); N=S[inv]
N/=np.linalg.norm(N,axis=1,keepdims=True)+1e-12
# smooth the normals a little over the surface, so seams in the sculpt do not show as stitches
Fi=inv[I]; Ed=np.concatenate([Fi[:,[0,1]],Fi[:,[1,2]],Fi[:,[2,0]]]); Ed=np.concatenate([Ed,Ed[:,::-1]])
UN=np.zeros((inv.max()+1,3)); np.add.at(UN,inv,N); UN/=np.linalg.norm(UN,axis=1,keepdims=True)
deg=np.bincount(Ed[:,0],minlength=len(UN))[:,None]
for _ in range(1):
    S=np.zeros_like(UN); np.add.at(S,Ed[:,0],UN[Ed[:,1]]); UN=0.5*UN+0.5*S/np.maximum(deg,1); UN/=np.linalg.norm(UN,axis=1,keepdims=True)
N=UN[inv]
np.save('Q.npy',Q.astype(np.float32)); np.save('QN.npy',N.astype(np.float32))
Q.astype(np.float32).tofile('web/pos.bin'); N.astype(np.float32).tofile('web/nrm.bin')
print(Q.min(0),Q.max(0))
