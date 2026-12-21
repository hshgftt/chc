import { defineStore } from 'pinia'
import { ElMessage } from 'element-plus'

export type ToastKind = 'ok' | 'err' | 'warn' | 'info'

/** 提示消息统一走 Pinia：组件只调 push，测试 / devtools 也能看到最近提示。 */
export const useToastStore = defineStore('toast', {
  state: () => ({
    recent: [] as Array<{ id: number; message: string; kind: ToastKind; at: number }>,
  }),
  actions: {
    push(message: string, kind: ToastKind = 'info') {
      const item = { id: Date.now() + Math.random(), message: String(message), kind, at: Date.now() }
      this.recent = [item, ...this.recent].slice(0, 8)
      if (kind === 'ok') ElMessage.success(item.message)
      else if (kind === 'err') ElMessage.error(item.message)
      else if (kind === 'warn') ElMessage.warning(item.message)
      else ElMessage.info(item.message)
    },
    clear() {
      this.recent = []
    },
  },
})
