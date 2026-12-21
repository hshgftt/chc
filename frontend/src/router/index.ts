import { createRouter, createWebHashHistory, type RouteRecordRaw } from 'vue-router'

const routes: RouteRecordRaw[] = [
  { path: '/', redirect: '/development-planning' },
  {
    path: '/dashboard',
    name: 'dashboard',
    component: () => import('@/views/Dashboard.vue'),
    meta: { title: '车型看板' },
  },
  {
    path: '/development-planning',
    name: 'development-planning',
    component: () => import('@/views/DevelopmentPlanning.vue'),
    meta: { title: '开发策划' },
  },
  {
    path: '/target-definition',
    name: 'target-definition',
    component: () => import('@/views/TargetDefinition.vue'),
    meta: { title: '目标定义' },
  },
  // ---------------- 平台开发 → 三级页面 ----------------
  {
    path: '/platform/:platformId/basic',
    name: 'platform-basic',
    component: () => import('@/views/PlatformBasic.vue'),
    meta: { title: '基本信息' },
  },
  {
    path: '/platform/:platformId/target',
    name: 'platform-target',
    component: () => import('@/views/PlatformTarget.vue'),
    meta: { title: '平台目标' },
  },
  {
    path: '/platform/:platformId/system-target',
    name: 'platform-system-target',
    component: () => import('@/views/PlatformPageView.vue'),
    meta: { title: '系统&零部件性能目标', page: 'system-target' },
  },
  {
    path: '/platform/:platformId/:page',
    name: 'platform-generic',
    component: () => import('@/views/PlatformPageView.vue'),
    meta: { title: '平台开发' },
  },
]

export default createRouter({
  history: createWebHashHistory(),
  routes,
})
