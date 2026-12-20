import test from 'node:test'
import assert from 'node:assert/strict'
import {localResult,parseRemote,createAiEngine} from '../src/personal/ai-rules.js'
test('本地摘要确定且标签不超过五项，空匹配允许空数组',() => {
  const body='Python Flask 学习。SQLite 数据库保存笔记。今天复习课程。'
  assert.equal(localResult('summary',body),localResult('summary',body))
  assert.ok(localResult('tags',body).includes('Python'));assert.ok(localResult('tags',body).length<=5)
  assert.deepEqual(localResult('tags','。！？'),[])
})
test('无Key不发请求，本地协议保留截取标记',async () => {
  let calls=0
  const engine=createAiEngine({settings:async () => ({hasKey:false}),remote:async () => {calls++}})
  const result=await engine('tags','Python 学习',true)
  assert.equal(calls,0);assert.equal(result.engine,'local');assert.equal(result.reason,'no_key');assert.equal(result.input_truncated,true)
})
test('API成功以及JSON代码围栏、标签去重',async () => {
  const engine=createAiEngine({settings:async () => ({hasKey:true}),remote:async () => ({content:'```json\n{"summary":"课程复习摘要"}\n```'})})
  assert.deepEqual(await engine('summary','课程复习'),{summary:'课程复习摘要',engine:'api',input_truncated:false})
  assert.deepEqual(parseRemote('tags','{"tags":["学习","学习"]}'),['学习'])
})
test('非法远程结果降级而且不自动重试',async () => {
  for(const content of ['bad json','{"summary":""}','{"summary":false}','{"tags":[100]}','{"tags":["a","b","c","d","e","f"]}']) {
    let calls=0
    const engine=createAiEngine({settings:async () => ({hasKey:true}),remote:async () => {calls++;return {content}}})
    const result=await engine(content.includes('tags') ? 'tags' : 'summary','Python 学习')
    assert.equal(result.engine,'local');assert.equal(result.reason,'invalid_response');assert.equal(calls,1)
  }
})
test('断网和错误Key降级，超时等待有上限',async () => {
  const broken=createAiEngine({settings:async () => ({hasKey:true}),remote:async () => {throw new Error('api_error')}})
  assert.equal((await broken('summary','Python 学习')).reason,'api_error')
  let calls=0
  const slow=createAiEngine({settings:async () => ({hasKey:true}),remote:() => {calls++;return new Promise(() => {})},timeout:10})
  const start=Date.now(),result=await slow('tags','Python 学习')
  assert.equal(result.reason,'timeout');assert.equal(result.engine,'local');assert.equal(calls,1);assert.ok(Date.now()-start<500)
})
test('401/403 会明确标记为认证失败',async () => {
  for(const reason of ['auth_error']) {
    const engine=createAiEngine({settings:async () => ({hasKey:true}),remote:async () => {throw new Error(reason)}})
    const result=await engine('summary','Python 学习')
    assert.equal(result.engine,'local');assert.equal(result.reason,reason)
  }
})
test('AI思维导图返回严格 node_tree，且本地模式也可用',async () => {
  const local=createAiEngine({settings:async () => ({hasKey:false}),remote:async () => {throw new Error('should not call')}})
  const localResultValue=await local('mindmap','笔记标题：课程复习\n\n第一章\n第二章')
  assert.equal(localResultValue.engine,'local');assert.equal(localResultValue.map_json.data.topic,'课程复习');assert.equal(localResultValue.map_json.data.children.length,2)
  const remote=createAiEngine({settings:async () => ({hasKey:true}),remote:async () => ({content:JSON.stringify({map_json:{format:'node_tree',data:{id:'root',topic:'模型根',children:[{id:'a',topic:'接口',children:[]}]}}})})})
  const remoteResult=await remote('mindmap','课程复习')
  assert.equal(remoteResult.engine,'api');assert.equal(remoteResult.map_json.data.children[0].topic,'接口')
})
test('原生拒绝无效的远程导图时，保留错误原因并生成本地导图',async () => {
  const engine=createAiEngine({
    settings:async () => ({hasKey:true}),
    remote:async () => {throw new Error('invalid_response')},
  })
  const result=await engine('mindmap','笔记标题：课程复习\n\n复习数据库\n编写接口测试')
  assert.equal(result.engine,'local')
  assert.equal(result.reason,'invalid_response')
  assert.deepEqual(result.map_json.data.children.map(node => node.topic),['复习数据库','编写接口测试'])
})

test('闪卡远程结果校验失败时按正文标题和冒号问答降级',async () => {
  const body='# 笔记\n## 索引\n加快查询。\n事务：原子提交。'
  const engine=createAiEngine({settings:async () => ({hasKey:true}),remote:async () => ({
    content:JSON.stringify({flashcards:[{front:'缺答案'}]}),
  })})
  const fallback=await engine('flashcards',body)
  assert.equal(fallback.reason,'invalid_response')
  assert.deepEqual(fallback.flashcards,[{front:'事务',back:'原子提交。'},{front:'索引',back:'加快查询。'}])
  const remote=createAiEngine({settings:async () => ({hasKey:true}),remote:async () => ({
    content:JSON.stringify({flashcards:[{front:' 事务 ',back:'原子提交。'}]}),
  })})
  assert.deepEqual(await remote('flashcards',body),{
    engine:'api',input_truncated:false,flashcards:[{front:'事务',back:'原子提交。'}],
  })
})
