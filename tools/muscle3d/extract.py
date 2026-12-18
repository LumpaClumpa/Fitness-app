import json,struct,numpy as np,sys
d=open('/home/claude/src3d/aaron/model.glb','rb').read()
l=struct.unpack('<I',d[12:16])[0]; j=json.loads(d[20:20+l])
bo=20+l; bl=struct.unpack('<I',d[bo:bo+4])[0]; bin_=d[bo+8:bo+8+bl]
def acc(i):
    a=j['accessors'][i]; bv=j['bufferViews'][a['bufferView']]
    off=bv.get('byteOffset',0)+a.get('byteOffset',0)
    n={'VEC3':3,'SCALAR':1}[a['type']]; dt={5126:np.float32,5125:np.uint32}[a['componentType']]
    return np.frombuffer(bin_,dt,a['count']*n,off).reshape(-1,n) if n>1 else np.frombuffer(bin_,dt,a['count'],off)
p=j['meshes'][0]['primitives'][0]
P=acc(p['attributes']['POSITION']).copy(); N=acc(p['attributes']['NORMAL']).copy(); I=acc(p['indices']).copy()
print(j['nodes'])
np.save('P.npy',P); np.save('N.npy',N); np.save('I.npy',I)
print(P.shape,I.shape, P.min(0),P.max(0))
