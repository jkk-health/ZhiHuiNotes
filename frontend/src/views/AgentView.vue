<script setup>
// 知识问答：调用独立 Agent 的 /api/ai/* 接口，支持多轮、来源引用与索引重建。
import { computed, nextTick, onMounted, ref } from 'vue'
import { marked } from 'marked'
import DOMPurify from 'dompurify'
import { api } from '../api'

marked.setOptions({ gfm: true, breaks: true })

const status = ref(null)
const messages = ref([]) // {role, content, sources, steps, engine, loading}
const question = ref('')
const mode = ref('rag')
const sending = ref(false)
const reindexing = ref(false)
const error = ref('')
const scrollEl = ref(null)
const conversations = ref([])
const conversationId = ref(null)
const memories = ref([])
const memoryText = ref('')
const showMemory = ref(false)

const suggestions = [
  '帮我总结最近学的知识点',
  '我今天还有哪些待办？',
  '1+1等于多少？',
  '我最近在忙什么？',
]

const indexText = computed(() => {
  if (!status.value) return '索引加载中…'
  const s = status.value
  return `${s.notes} 篇 / ${s.chunks} 个切片 / ${s.embedded} 条向量`
})

const engineText = computed(() => {
  const s = status.value
  if (!s) return ''
  return `${s.embedding_enabled ? '向量 + 关键词' : '关键词'}检索 · ${s.llm_enabled ? s.llm_model : '本地摘录'}`
})

function render(text) {
  return DOMPurify.sanitize(marked.parse(text || ''))
}

async function loadStatus() {
  try {
    status.value = await api.get('/api/ai/status')
  } catch (e) {
    error.value = e.message
  }
}

async function loadConversations() {
  try {
    const data = await api.get('/api/ai/conversations')
    conversations.value = data.conversations || []
  } catch (e) {
    error.value = e.message
  }
}

async function openConversation(id) {
  if (!id) {
    newConversation()
    return
  }
  try {
    const data = await api.get(`/api/ai/conversations/${id}`)
    conversationId.value = data.id
    messages.value = (data.messages || []).map((message) => ({
      role: message.role,
      content: message.content,
      sources: message.sources || [],
      steps: [],
      engine: message.mode || 'local',
      loading: false,
    }))
    scrollToBottom()
  } catch (e) {
    error.value = e.message
  }
}

function newConversation() {
  conversationId.value = null
  messages.value = []
}

function onSelectConversation(value) {
  openConversation(Number(value) || null)
}

async function loadMemories() {
  try {
    const data = await api.get('/api/ai/memory')
    memories.value = data.memories || []
  } catch (e) {
    error.value = e.message
  }
}

async function addMemory() {
  const content = memoryText.value.trim()
  if (!content) return
  try {
    await api.post('/api/ai/memory', { content })
    memoryText.value = ''
    await loadMemories()
  } catch (e) {
    error.value = e.message
  }
}

async function removeMemory(memory) {
  try {
    await api.del(`/api/ai/memory/${memory.id}`)
    await loadMemories()
  } catch (e) {
    error.value = e.message
  }
}

async function reindex() {
  reindexing.value = true
  error.value = ''
  try {
    const res = await api.post('/api/ai/reindex')
    await loadStatus()
    messages.value.push({
      role: 'assistant',
      content: `索引已重建：${res.notes} 篇笔记、${res.chunks} 个切片` +
        (res.embedded ? `，本次向量化 ${res.embedded} 条。` : '（未配置 Embedding，使用关键词检索）'),
      sources: [],
      steps: [],
      engine: 'local',
    })
    scrollToBottom()
  } catch (e) {
    error.value = e.message
  } finally {
    reindexing.value = false
  }
}

function scrollToBottom() {
  nextTick(() => {
    if (scrollEl.value) scrollEl.value.scrollTop = scrollEl.value.scrollHeight
  })
}

function historyPayload() {
  return messages.value
    .filter((m) => !m.loading && (m.role === 'user' || m.role === 'assistant'))
    .slice(-6)
    .map((m) => ({ role: m.role, content: m.content || '' }))
}

function stepLabel(step) {
  if (step.tool === 'get_note') return `读取笔记 #${step.note_id}`
  if (step.tool === 'list_recent_notes') {
    const label = step.days === 0 ? '今天' : step.days === 1 ? '昨天' : `最近 ${step.days} 天`
    return `查看${label}的笔记`
  }
  if (step.tool === 'list_todos') {
    const status = { pending: '未完成', done: '已完成', all: '全部' }[step.status] || '全部'
    const due = { today: '今天', week: '本周', overdue: '已逾期', all: '不限' }[step.due] || '不限'
    return `筛选待办（${status} / ${due}）`
  }
  return `搜索「${step.query}」`
}

async function send(text) {
  const q = (text ?? question.value).trim()
  if (!q || sending.value) return
  error.value = ''
  const history = historyPayload()
  messages.value.push({ role: 'user', content: q })
  const placeholder = { role: 'assistant', loading: true, content: '', sources: [], steps: [] }
  messages.value.push(placeholder)
  question.value = ''
  sending.value = true
  scrollToBottom()

  try {
    const res = await api.post('/api/ai/ask', {
      question: q,
      mode: mode.value,
      history,
      conversation_id: conversationId.value || undefined,
    })
    conversationId.value = res.conversation_id || conversationId.value
    Object.assign(placeholder, {
      loading: false,
      content: res.answer,
      sources: res.sources || [],
      steps: res.steps || [],
      engine: res.mode,
    })
    loadConversations()
  } catch (e) {
    Object.assign(placeholder, {
      loading: false,
      content: `抱歉，这次没能回答：${e.message}`,
      sources: [],
      steps: [],
      engine: 'error',
    })
  } finally {
    sending.value = false
    scrollToBottom()
    loadStatus()
  }
}

onMounted(async () => {
  await Promise.all([loadStatus(), loadMemories(), loadConversations()])
  if (conversations.value.length) {
    await openConversation(conversations.value[0].id)
  }
})
</script>

<template>
  <div class="zh-module agent-page p-4">
    <div class="d-flex flex-wrap justify-content-between align-items-start gap-2 mb-3">
      <div>
        <h1 class="h4 mb-1">知识问答</h1>
        <p class="text-muted mb-0">基于你的全部笔记检索并回答，每条结论都标注原文来源。</p>
      </div>
      <div class="d-flex align-items-center gap-2">
        <span class="badge bg-light text-dark border">{{ indexText }}</span>
        <button class="btn btn-sm btn-outline-secondary" :disabled="reindexing" @click="reindex">
          {{ reindexing ? '正在重建…' : '重建索引' }}
        </button>
      </div>
    </div>

    <div class="d-flex flex-wrap align-items-center gap-2 mb-2">
      <select
        class="form-select form-select-sm history-select"
        :value="conversationId ?? ''"
        aria-label="历史会话"
        @change="onSelectConversation($event.target.value)"
      >
        <option value="">新对话</option>
        <option v-for="item in conversations" :key="item.id" :value="item.id">
          {{ item.title || '未命名对话' }}
        </option>
      </select>
      <button class="btn btn-sm btn-outline-secondary" @click="newConversation">新对话</button>
      <button class="btn btn-sm btn-outline-secondary" @click="showMemory = !showMemory">
        长期记忆 {{ memories.length }}
      </button>
      <span class="small text-muted">对话会自动保存，刷新后可以继续</span>
    </div>

    <div v-if="showMemory" class="zh-card memory-panel p-3 mb-2">
      <div class="d-flex justify-content-between align-items-center mb-2">
        <strong class="small">长期记忆</strong>
        <button class="btn btn-sm btn-link p-0 text-muted" @click="showMemory = false">收起</button>
      </div>
      <p class="small text-muted mb-2">对话里说“记住：……”也会自动保存到这里；回答时会带上这些记忆。</p>
      <div v-if="!memories.length" class="small text-muted mb-2">还没有长期记忆。</div>
      <div v-for="memory in memories" :key="memory.id" class="memory-item">
        <span>{{ memory.content }}</span>
        <button class="btn btn-sm btn-link text-danger p-0" @click="removeMemory(memory)">删除</button>
      </div>
      <div class="input-group input-group-sm mt-2">
        <input
          v-model="memoryText"
          class="form-control"
          maxlength="200"
          placeholder="例如：我在准备考研，回答尽量简洁"
          @keydown.enter.prevent="addMemory"
        />
        <button class="btn btn-outline-secondary" :disabled="!memoryText.trim()" @click="addMemory">添加</button>
      </div>
    </div>

    <div class="d-flex flex-wrap align-items-center gap-2 small text-muted mb-2">
      <span class="status-dot" :class="{ on: status?.llm_enabled }"></span>
      <span>{{ engineText }}</span>
      <span v-if="status && !status.llm_enabled" class="text-warning-emphasis">
        · 未配置 DEEPSEEK_API_KEY，当前只返回原文摘录
      </span>
      <span v-else-if="status?.llm_error" class="text-warning-emphasis">· {{ status.llm_error }}</span>
    </div>

    <div v-if="error" class="alert alert-danger py-2">{{ error }}</div>

    <section class="zh-card agent-chat">
      <div ref="scrollEl" class="agent-messages">
        <div v-if="!messages.length" class="agent-empty">
          <div class="empty-icon">🧠</div>
          <div class="empty-title">问点什么，我会翻遍你的笔记</div>
          <p class="empty-sub">支持跨笔记归纳、找关联、按主题整理；答案下方给出引用片段，可点回原文核对。</p>
          <div class="d-flex flex-wrap gap-2 justify-content-center">
            <button v-for="item in suggestions" :key="item" class="btn btn-sm btn-outline-secondary" @click="send(item)">
              {{ item }}
            </button>
          </div>
        </div>

        <div v-for="(message, index) in messages" :key="index" class="agent-msg" :class="message.role">
          <div v-if="message.role === 'user'" class="bubble user-bubble">{{ message.content }}</div>
          <div v-else class="bubble agent-bubble">
            <div v-if="message.loading" class="typing">
              <span></span><span></span><span></span><em>正在检索你的笔记…</em>
            </div>
            <template v-else>
              <div class="md-preview" v-html="render(message.content)"></div>

              <div v-if="message.steps?.length" class="steps">
                检索过程：
                <span v-for="(step, i) in message.steps" :key="i" class="step">
                  {{ stepLabel(step) }}
                  <b>{{ step.count }}</b>
                </span>
              </div>

              <div v-if="message.sources?.length" class="sources">
                <div class="sources-title">来源片段</div>
                <RouterLink
                  v-for="source in message.sources"
                  :key="source.index"
                  :to="source.kind === 'todo' ? `/todos?id=${source.todo_id}` : `/notes?id=${source.note_id}`"
                  class="source-item"
                >
                  <span class="ref">[{{ source.index }}]</span>
                  <span class="source-body">
                    <span class="source-title">
                      <span v-if="source.kind === 'todo'" class="kind-badge">待办</span>
                      <template v-else>《{{ source.title }}》</template>
                      <template v-if="source.kind === 'todo'">{{ source.title }}</template>
                      <span v-if="source.date" class="source-date">{{ source.date }}</span>
                      <span v-if="source.heading" class="source-heading">/ {{ source.heading }}</span>
                      <span v-if="source.kind !== 'todo' && !source.recent" class="score">{{ Math.round((source.score || 0) * 100) }}%</span>
                    </span>
                    <span class="snippet">{{ source.snippet || '（仅标题）' }}</span>
                  </span>
                </RouterLink>
              </div>

              <div class="engine-line">
                {{
                  message.engine === 'agent'
                    ? 'Agent 多轮检索'
                    : message.engine === 'api'
                      ? 'RAG 检索增强'
                      : message.engine === 'chat'
                        ? '通用对话'
                        : message.engine === 'memory'
                          ? '长期记忆'
                          : message.engine === 'error'
                            ? '请求失败'
                            : '本地检索（未配置大模型，仅摘录原文）'
                }}
              </div>
            </template>
          </div>
        </div>
      </div>

      <div class="agent-composer">
        <textarea
          v-model="question"
          class="form-control"
          rows="2"
          maxlength="500"
          placeholder="问你的笔记，例如：我上次复习数据库时记了哪些重点？"
          @keydown.enter.exact.prevent="send()"
        ></textarea>
        <div class="d-flex align-items-center gap-2 mt-2">
          <select v-model="mode" class="form-select form-select-sm mode-select" aria-label="问答模式">
            <option value="rag">快速（检索一次）</option>
            <option value="agent">Agent（自动多轮检索）</option>
          </select>
          <span class="small text-muted flex-grow-1">Enter 发送 · Shift + Enter 换行</span>
          <button class="btn btn-primary btn-sm" :disabled="sending || !question.trim()" @click="send()">
            {{ sending ? '思考中…' : '发送' }}
          </button>
        </div>
      </div>
    </section>
  </div>
</template>

<style scoped>
.agent-page {
  display: flex;
  flex-direction: column;
  height: 100%;
  min-height: 0;
}

.status-dot {
  width: 7px;
  height: 7px;
  border-radius: 50%;
  background: #b0b8bf;
  display: inline-block;
}

.status-dot.on {
  background: var(--zh-brand);
  box-shadow: 0 0 0 3px var(--zh-brand-light);
}

.agent-chat {
  flex: 1;
  min-height: 460px;
  display: flex;
  flex-direction: column;
  overflow: hidden;
}

.history-select {
  width: auto;
  max-width: 260px;
  color: var(--zh-ink-soft);
  font-size: 0.8rem;
}

.memory-panel {
  background: #fbfcfd;
}

.memory-item {
  display: flex;
  justify-content: space-between;
  gap: 12px;
  padding: 5px 0;
  border-bottom: 1px solid #f1f4f5;
  font-size: 0.84rem;
}

.memory-item:last-of-type {
  border-bottom: none;
}

.agent-messages {
  flex: 1;
  min-height: 0;
  overflow-y: auto;
  padding: 20px 22px;
  display: flex;
  flex-direction: column;
  gap: 14px;
}

.agent-empty {
  margin: auto;
  max-width: 560px;
  text-align: center;
  padding: 24px;
}

.empty-icon {
  font-size: 2.4rem;
}

.empty-title {
  font-weight: 700;
  margin-top: 8px;
}

.empty-sub {
  color: var(--zh-ink-soft);
  font-size: 0.86rem;
  line-height: 1.6;
  margin: 6px 0 16px;
}

.agent-msg {
  display: flex;
}

.agent-msg.user {
  justify-content: flex-end;
}

.bubble {
  max-width: 88%;
  padding: 12px 15px;
  border-radius: 14px;
}

.user-bubble {
  max-width: 76%;
  background: var(--zh-brand);
  color: #fff;
  border-radius: 14px 14px 3px 14px;
  line-height: 1.6;
  white-space: pre-wrap;
}

.agent-bubble {
  background: #fbfcfd;
  border: 1px solid #e7ecee;
  border-radius: 14px 14px 14px 3px;
}

.agent-bubble :deep(.md-preview) {
  font-size: 0.92rem;
}

.typing {
  display: flex;
  align-items: center;
  gap: 5px;
  color: var(--zh-ink-soft);
  font-size: 0.85rem;
}

.typing span {
  width: 6px;
  height: 6px;
  border-radius: 50%;
  background: var(--zh-brand);
  animation: blink 1.2s infinite ease-in-out;
}

.typing span:nth-child(2) { animation-delay: 0.2s; }
.typing span:nth-child(3) { animation-delay: 0.4s; }
.typing em { margin-left: 6px; font-style: normal; }

@keyframes blink {
  0%, 80%, 100% { opacity: 0.25; }
  40% { opacity: 1; }
}

.steps {
  margin-top: 10px;
  font-size: 0.75rem;
  color: var(--zh-ink-soft);
  display: flex;
  flex-wrap: wrap;
  gap: 6px;
  align-items: center;
}

.step {
  background: #eef5f3;
  border-radius: 999px;
  padding: 2px 8px;
  color: var(--zh-brand-dark);
}

.step b { margin-left: 3px; }

.sources {
  margin-top: 14px;
  border-top: 1px dashed #dfe6e9;
  padding-top: 10px;
}

.sources-title {
  font-size: 0.75rem;
  color: var(--zh-ink-soft);
  letter-spacing: 0.04em;
  margin-bottom: 4px;
}

.source-item {
  display: flex;
  gap: 8px;
  padding: 7px 0;
  border-bottom: 1px solid #f1f4f5;
  color: inherit;
  text-decoration: none;
}

.source-item:last-child { border-bottom: none; }

.source-item:hover .source-title { color: var(--zh-brand-dark); }

.ref {
  color: var(--zh-brand-dark);
  font-size: 0.75rem;
  font-weight: 700;
  flex-shrink: 0;
}

.source-body { min-width: 0; }

.source-title {
  display: block;
  font-size: 0.82rem;
  font-weight: 600;
}

.source-heading {
  color: var(--zh-ink-soft);
  font-weight: 400;
}

.source-date {
  margin-left: 6px;
  font-weight: 400;
  font-size: 0.7rem;
  color: #8a949c;
}

.kind-badge {
  display: inline-block;
  margin-right: 5px;
  padding: 0 6px;
  border-radius: 999px;
  background: #fff3cd;
  color: #8a6d3b;
  font-size: 0.68rem;
  font-weight: 600;
  vertical-align: 1px;
}

.score {
  margin-left: 6px;
  font-weight: 400;
  font-size: 0.72rem;
  color: #8a949c;
}

.snippet {
  display: -webkit-box;
  -webkit-line-clamp: 2;
  -webkit-box-orient: vertical;
  overflow: hidden;
  color: var(--zh-ink-soft);
  font-size: 0.78rem;
  line-height: 1.55;
  margin-top: 2px;
}

.engine-line {
  margin-top: 8px;
  text-align: right;
  font-size: 0.7rem;
  color: #9aa4ab;
}

.agent-composer {
  border-top: 1px solid #e7ecee;
  padding: 12px 16px 14px;
  background: #fff;
}

.agent-composer textarea {
  resize: none;
  font-size: 0.9rem;
}

.agent-composer textarea:focus {
  border-color: var(--zh-brand);
  box-shadow: 0 0 0 3px var(--zh-brand-light);
}

.mode-select {
  width: auto;
  color: var(--zh-ink-soft);
  font-size: 0.78rem;
}
</style>
