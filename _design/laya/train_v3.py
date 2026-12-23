from compare import *
def read(name):return json.loads(Path(name+'.json').read_text('utf8'))
@torch.inference_mode()
def main():
 agent=laya.Agent(str(Path('weights').resolve()),device='cuda')
 train=read('train_v3')
 tests=read('holdout_v3')
 texts=[x for x,y in train]+[x for v in tests.values() for x,y in v]
 z=[]
 for i in range(0,len(texts),24):
  b=agent.tok(texts[i:i+24],return_tensors='pt',padding='max_length',max_length=128,truncation=False)
  ids=b['input_ids'].cuda()
  mask=b['attention_mask'].cuda()
  assert ids.shape[1]==128
  with torch.autocast('cuda',dtype=torch.bfloat16):
   h=agent.model.encoder(input_ids=ids,attention_mask=mask).last_hidden_state.float()
  z.append(torch.nn.functional.normalize((h*mask.unsqueeze(-1)).sum(1)).cpu().numpy())
  if i%480==0:print(i)
 z=np.concatenate(z).astype(float)
 assert np.isfinite(z).all()
 X=z[:len(train)]
 center=X.mean(0)
 X=X-center
 y=np.array([y*2-1 for x,y in train])
 w=np.linalg.solve(X.T@X+0.1*np.eye(X.shape[1]),X.T@y)
 np.savez('encoder_head_v3.npz',w=w,center=center)
 print('train',np.mean(((X@w)>=0)==(y>0)))
 np.save('eval_v3.npy',z[len(train):])
 old=np.load('encoder_head_v2.npz')
 off=len(train)
 for name,v in tests.items():
  U=z[off:off+len(v)]
  off+=len(v)
  for pred in [(U-old['center'])@old['w']>=0,(U-center)@w>=0]:
   print(name,sum(p==y for p,(x,y) in zip(pred,v)),[i+1 for i,(p,(x,y)) in enumerate(zip(pred,v)) if p!=y])
if __name__=='__main__':main()
