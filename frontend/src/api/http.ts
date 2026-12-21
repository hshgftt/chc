import axios from 'axios'

const http = axios.create({ baseURL: '/api', timeout: 30000 })

/** 演示用：当前操作用户（X-User-Id 传 employee_no 或用户 id）；未设置时后端默认管理员 */
export function getCurrentUserId(): string {
  try {
    return localStorage.getItem('vd.userId') || ''
  } catch {
    return ''
  }
}

export function setCurrentUserId(id: string) {
  try {
    if (id) localStorage.setItem('vd.userId', id)
    else localStorage.removeItem('vd.userId')
  } catch {
    /* 忽略存储异常 */
  }
}

http.interceptors.request.use((config) => {
  const uid = getCurrentUserId()
  if (uid) {
    config.headers = config.headers || ({} as any)
    ;(config.headers as any)['X-User-Id'] = uid
  }
  return config
})

http.interceptors.response.use(
  (resp) => resp.data,
  (error) => {
    const data = error?.response?.data || {}
    const detail = data.detail
    let message = ''
    if (typeof detail === 'string') message = detail
    else if (Array.isArray(detail)) message = detail.map((d: any) => d.msg || JSON.stringify(d)).join('; ')
    else if (detail) message = JSON.stringify(detail)
    else message = error?.message || '请求失败'
    const err: any = new Error(message)
    err.code = data.code
    if (data.conflicts) err.conflicts = data.conflicts
    return Promise.reject(err)
  },
)

export default http
