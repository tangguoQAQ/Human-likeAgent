from compare import *
from policy_v3 import mode
@torch.inference_mode()
def main():
 agent=laya.Agent(str(Path('weights').resolve()),device='cuda')
 head=np.load('encoder_head_v3.npz')
 w,center=head['w'],head['center']
 ids=torch.ones((1,128),device='cuda',dtype=torch.long)
 mask=torch.ones_like(ids)
 def forward():
  with torch.autocast('cuda',dtype=torch.bfloat16):
   h=agent.model.encoder(input_ids=ids,attention_mask=mask).last_hidden_state.float()
  return torch.nn.functional.normalize((h*mask.unsqueeze(-1)).sum(1))
 s=torch.cuda.Stream()
 s.wait_stream(torch.cuda.current_stream())
 with torch.cuda.stream(s):
  for _ in range(4):forward()
 torch.cuda.current_stream().wait_stream(s)
 g=torch.cuda.CUDAGraph()
 with torch.cuda.graph(g,stream=s):out=forward()
 def decide(text):
  t=time.perf_counter()
  policy=mode(text)
  if policy and '--test' not in sys.argv:
   return dict(invoke_slow=policy[0],route_source=policy[1],score=None,ms=round((time.perf_counter()-t)*1000,3))
  inp=agent.tok(norm(text),return_tensors='pt',padding='max_length',max_length=128,truncation=False)
  if inp['input_ids'].shape[-1]>128:return dict(invoke_slow=True,reason='超过128 token，转慢循环')
  ids.copy_(inp['input_ids'])
  mask.copy_(inp['attention_mask'])
  g.replay()
  score=float((out.cpu().numpy()[0]-center)@w)
  if not np.isfinite(score):raise ValueError('invalid score')
  return dict(invoke_slow=policy[0] if policy else score>=0,route_source=policy[1] if policy else "model",score=score,ms=round((time.perf_counter()-t)*1000,3))
 decide('你好')
 if '--test' in sys.argv:
  tests=json.loads(Path('holdout_v3.json').read_text('utf8'))
  data=[(k,x,y) for k,v in tests.items() for x,y in v]
  old=np.load('encoder_head_v2.npz')
  rows=[]
  for rnd in range(3):
   for k,x,y in data:
    a=decide(x)
    before=float((out.cpu().numpy()[0]-old['center'])@old['w'])
    rows.append(dict(group=k,text=x,expected=bool(y),old=before>=0,**a))
  assert all(a['invoke_slow']==b['invoke_slow'] for a,b in zip(rows,rows[len(data):]))
  print('latency',np.percentile([x['ms'] for x in rows],[50,95]))
  for k in tests:
   r=[a for a in rows[:len(data)] if a['group']==k]
   for key in ('old','invoke_slow'):
    print(k,key,sum(a[key]==a['expected'] for a in r),[i+1 for i,a in enumerate(r) if a[key]!=a['expected']])
  Path('predictions_v3.json').write_text(json.dumps(rows,ensure_ascii=False,indent=1,allow_nan=False),'utf8')
 else:
  print('已就绪，输入 /exit 退出。score 是分类分数，非概率。')
  for line in sys.stdin:
   if line.strip()=='/exit':break
   if line.strip(): print(json.dumps(decide(line.strip()),ensure_ascii=False))
if __name__=='__main__':main()
