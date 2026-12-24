<script setup>
// 工作台分为左侧导航、中间列表、右侧内容区
// 三栏布局之「侧边导航列」：品牌 + 模块导航 + 用户信息（T1.1 接入真实登录态）
import { RouterLink, useRouter, useRoute } from 'vue-router'
import { provide, ref } from 'vue'
import { api } from '../api'
import { auth, clearUser } from '../stores/auth'
import { requestExit } from '../composables/useUnsaved'
import { isPersonal } from '../personal/platform'
import AppIcon from '../components/AppIcon.vue'
import AppMark from '../components/AppMark.vue'
import ProfileAvatar from '../components/ProfileAvatar.vue'
import { appearance } from '../stores/appearance'
import CommandPalette from '../components/CommandPalette.vue'

const router = useRouter()
const route = useRoute()
const palette = ref(null)
provide('openPalette', () => palette.value.open())

const collapsed = ref(false)
const mobileItems = [
  { to: '/notes', label: '笔记', icon: 'note' },
  { to: '/todos', label: '待办', icon: 'todo' },
  { to: '/study', label: '学习', icon: 'study' },
  { to: '/tools', label: '工具', icon: 'tools' },
  { to: '/settings', label: '设置', icon: 'settings' },
]
const navItems = [
  { to: '/dashboard', label: '概览', icon: 'dashboard', group: '工作台' },
  { to: '/notes', label: '笔记', icon: 'note' },
  { to: '/todos', label: '待办', icon: 'todo' },
  { to: '/flashcards', label: '复习', icon: 'flashcards' },
  { to: '/mindmaps', label: '思维导图', icon: 'mindmap', group: '知识与生活' },
  { to: '/graph', label: '知识图谱', icon: 'graph' },
  { to: '/study', label: '学习', icon: 'study' },
  { to: '/bills', label: '记账', icon: 'bills' },
  { to: '/settings', label: '设置', icon: 'settings' },
]

async function logout() {
  if (!(await requestExit())) return
  try {
    await api.post('/api/auth/logout')
  } catch {
    // 退出接口失败也照常清理本地登录态
  }
  clearUser()
  router.push('/login')
}
</script>

<template>
  <div class="zh-workbench" :class="{'is-personal':isPersonal}">
    <aside class="zh-sidebar" :class="{'is-sidebar-collapsed': collapsed}">
      <div class="brand">
        <ProfileAvatar :value="appearance.avatar" />
        <div class="brand-copy"><span>智汇笔记</span><small>{{ appearance.displayName || '你的个人学习空间' }}</small></div>
        <button type="button" class="sidebar-toggle d-none d-lg-flex" aria-controls="desktop-nav"
          :aria-expanded="!collapsed" :aria-label="collapsed ? '展开侧栏' : '收起侧栏'"
          :title="collapsed ? '展开侧栏' : '收起侧栏'" @click="collapsed = !collapsed">
          <AppIcon :name="collapsed ? 'sidebarExpand' : 'sidebarCollapse'" />
        </button>
        <button type="button" class="btn btn-sm btn-outline-secondary d-lg-none ms-auto text-nowrap"
          aria-haspopup="dialog" aria-label="全局搜索" @click="palette.open()">搜索</button>
      </div>
      <button type="button" class="sidebar-search d-none d-lg-flex" title="全局搜索 (Ctrl / ⌘ K)"
        aria-haspopup="dialog" aria-keyshortcuts="Control+K Meta+K" aria-label="全局搜索" @click="palette.open()">
        <AppIcon name="search" /><span>全局搜索</span><kbd>Ctrl / ⌘ K</kbd>
      </button>
      <nav id="desktop-nav" class="zh-desktop-nav" aria-label="工作台导航">
        <template v-for="item in navItems" :key="item.to">
          <span v-if="item.group" class="nav-group">{{ item.group }}</span>
          <RouterLink :to="item.to" :aria-label="item.label" :title="item.label">
            <AppIcon :name="item.icon" /><span>{{ item.label }}</span>
          </RouterLink>
        </template>
      </nav>
      <nav v-if="isPersonal" class="zh-mobile-nav" aria-label="手机导航">
        <RouterLink v-for="item in mobileItems" :key="item.to" :to="item.to" :class="{'router-link-active':item.to==='/tools' && ['/mindmaps','/bills','/graph','/flashcards','/dashboard'].includes(route.path)}">
          <span aria-hidden="true"><AppIcon :name="item.icon" /></span><span>{{ item.label }}</span>
        </RouterLink>
      </nav>
      <div v-if="!isPersonal" class="side-foot">
        <div class="d-flex align-items-center justify-content-between gap-2">
          <span class="text-truncate"><AppIcon name="user" /> {{ appearance.displayName || auth.user?.username || '未登录' }}</span>
          <button class="sidebar-logout" aria-label="退出" title="退出" @click="logout">
            <AppIcon name="logout" /><span>退出</span>
          </button>
        </div>
      </div>
    </aside>

    <main class="zh-main">
      <RouterView />
    </main>
    <CommandPalette ref="palette" />
  </div>
</template>
