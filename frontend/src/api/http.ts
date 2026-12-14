import axios from 'axios'

const http = axios.create({ baseURL: '/api', timeout: 30000 })

http.interceptors.response.use(
  (resp) => resp.data,
  (error) => {
    const detail = error?.response?.data?.detail
    let message = ''
    if (typeof detail === 'string') message = detail
    else if (Array.isArray(detail)) message = detail.map((d: any) => d.msg || JSON.stringify(d)).join('; ')
    else if (detail) message = JSON.stringify(detail)
    else message = error?.message || '请求失败'
    return Promise.reject(new Error(message))
  },
)

export default http
