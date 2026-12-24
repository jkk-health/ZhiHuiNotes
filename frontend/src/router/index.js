// 路由守卫作用：未登录时跳转登录页并保留原访问路径
import { createRouter, createWebHistory } from 'vue-router'
import { auth, fetchMe } from '../stores/auth'
import { isPersonal } from '../personal/platform'

// 路由表：登录页独立，工作台页面共享三栏布局（侧边导航 + 内容区）
const routes = [
  {
    path: '/login',
    name: 'login',
    component: () => import('../views/LoginView.vue'),
  },
  {
    path: '/',
    component: () => import('../layouts/WorkbenchLayout.vue'),
    children: [
      { path: '', redirect: '/notes' },
      { path: 'notes', name: 'notes', component: () => import('../views/NotesView.vue') },
      { path: 'dashboard', name: 'dashboard', component: () => import('../views/DashboardView.vue') },
      { path: 'graph', name: 'graph', component: () => import('../views/GraphView.vue') },
      { path: 'flashcards', name: 'flashcards', component: () => import('../views/FlashcardsView.vue') },
      { path: 'todos', name: 'todos', component: () => import('../views/TodosView.vue') },
      { path: 'mindmaps', name: 'mindmaps', component: () => import('../views/MindmapsView.vue') },
      { path: 'bills', name: 'bills', component: () => import('../views/BillsView.vue') },
      { path: 'study', name: 'study', component: () => import('../views/StudyView.vue') },
      { path: 'tools', name: 'tools', component: () => import('../views/ToolsView.vue') },
      {path:'settings',name:'settings',component:() => import('../views/PersonalSettingsView.vue')},
    ],
  },
  { path: '/:pathMatch(.*)*', redirect: '/notes' },
]

const router = createRouter({
  history: createWebHistory(),
  scrollBehavior(to,from,savedPosition) {
    if(savedPosition) return savedPosition
    return to.path!==from.path ? {left:0,top:0} : false
  },
  routes,
})

router.beforeEach(async (to) => {
  if(isPersonal && to.name === 'login') return '/notes'
  if (!auth.ready) await fetchMe()
  if (to.name !== 'login' && !auth.user) return { name: 'login', query: { redirect: to.fullPath } }
})

export default router
