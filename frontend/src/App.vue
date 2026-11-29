<template>
  <div class="page">
    <!-- 登录界面 -->
    <div v-if="!isLoggedIn" class="login-overlay">
      <div class="login-card">
        <h2>智能船舶行为分析系统</h2>
        <p class="login-subtitle">请登录以访问系统</p>

        <div v-if="loginError" class="error-message">{{ loginError }}</div>

        <form @submit.prevent="handleLogin">
          <div class="form-group">
            <label>用户名</label>
            <input
              v-model="loginForm.username"
              type="text"
              placeholder="请输入用户名"
              required
            />
          </div>

          <div class="form-group">
            <label>密码</label>
            <input
              v-model="loginForm.password"
              type="password"
              placeholder="请输入密码"
              required
            />
          </div>

          <button type="submit" class="login-btn" :disabled="isLoggingIn">
            {{ isLoggingIn ? '登录中...' : '登录' }}
          </button>
        </form>

        <p class="demo-accounts">首次运行请按 README 创建本地演示账号。</p>
      </div>
    </div>

    <!-- 主界面 -->
    <div v-else>
      <header class="bar">
        <h2>智能船舶行为分析 </h2>
        <div class="header-right">
          <span class="user-info">{{ userInfo.role }} {{ userInfo.username ? `(${userInfo.username})` : '' }}</span>
          <span class="status">
            自动刷新: <span :style="{ color: autoRefreshEnabled ? '#4caf50' : '#ff9800' }">{{ autoRefreshEnabled ? '开启 (10秒)' : '关闭' }}</span>
          </span>
          <span v-if="isRefreshing" class="refresh-status"> 正在刷新...</span>
          <span v-else-if="lastRefreshTime" class="refresh-status"> {{ formatTime(lastRefreshTime) }}</span>
          <button @click="manualRefresh" :disabled="isRefreshing" class="refresh-btn">
            {{ isRefreshing ? '刷新中...' : ' 刷新' }}
          </button>
          <button @click="handleLogout" class="logout-btn">退出</button>
        </div>
      </header>

      <main class="layout">
        <section class="map-panel">
          <div id="map" class="map"></div>
        </section>
        <section class="side-panel">
          <div class="card">
            <h3>实时统计</h3>
            <div>在线船舶：{{ stats.total }}</div>
            <div>正常：{{ stats.normal }} / 预警：{{ stats.warning }} / 异常：{{ stats.alert }}</div>
          </div>
          <div class="card">
            <h3>状态分布</h3>
            <div ref="chartRef" class="chart"></div>
          </div>
          <div class="card">
            <h3>船舶列表</h3>
            <div v-if="ships.length === 0" class="no-data">暂无数据</div>
            <div v-else class="ship-list">
              <div v-for="ship in ships" :key="ship.mmsi" class="ship-item">
                <strong>{{ ship.ship_name }}</strong> ({{ ship.mmsi }})<br>
                <small>类型: {{ ship.ship_type }} | 状态: {{ ship.status }}</small>
              </div>
            </div>
          </div>
          <!-- 仅管理员和监管员可以推送数据 -->
          <div v-if="canPushData" class="card">
            <h3>推送测试</h3>
            <button @click="pushTestData" class="push-btn">推送测试位置数据</button>
          </div>

          <!-- AI 智能助手 -->
          <div class="card ai-card">
            <div class="ai-header">
              <h3>🤖 AI 智能助手</h3>
              <button @click="toggleChat" class="toggle-btn">
                {{ chatVisible ? '收起' : '展开' }}
              </button>
            </div>

            <div v-if="chatVisible" class="chat-panel">
              <div ref="chatContainer" class="chat-messages">
                <div v-if="chatMessages.length === 0" class="empty-chat">
                  <p>您好！我是船舶行为分析系统的智能助手。</p>
                  <p>您可以问我：</p>
                  <ul>
                    <li>当前有多少艘船舶在线？</li>
                    <li>有哪些告警需要处理？</li>
                    <li>帮我分析一下告警趋势</li>
                  </ul>
                </div>

                <div
                  v-for="(msg, index) in chatMessages"
                  :key="index"
                  :class="['message-bubble', msg.role]"
                >
                  <div class="message-content">{{ msg.content }}</div>
                </div>

                <div v-if="isSending" class="message-bubble assistant">
                  <div class="message-content typing">
                    <span></span><span></span><span></span>
                  </div>
                </div>
              </div>

              <div class="chat-input-area">
                <textarea
                  v-model="userInput"
                  @keydown="handleChatKeydown"
                  placeholder="输入您的问题... (Enter发送，Shift+Enter换行)"
                  :disabled="isSending"
                  rows="2"
                ></textarea>
                <button
                  @click="sendChatMessage"
                  :disabled="isSending || !userInput.trim()"
                  class="send-btn"
                >
                  {{ isSending ? '发送中...' : '发送' }}
                </button>
              </div>
            </div>
          </div>
        </section>
      </main>
    </div>
  </div>
</template>

<script setup>
import { onMounted, onBeforeUnmount, reactive, ref, computed, nextTick } from 'vue'
import axios from 'axios'
import * as echarts from 'echarts'
import L from 'leaflet'

const API_BASE = import.meta.env.VITE_API_BASE || ''

// 登录相关状态
const isLoggedIn = ref(false)
const isLoggingIn = ref(false)
const loginError = ref('')
const loginForm = reactive({ username: '', password: '' })
const userInfo = reactive({ username: '', role: '', company_id: null })

// 地图和数据状态
const markers = new Map()
const stats = reactive({ total: 0, normal: 0, warning: 0, alert: 0 })
const ships = ref([])
const chartRef = ref(null)
let chart
let map

// 定时轮询相关状态
const autoRefreshEnabled = ref(false)
const isRefreshing = ref(false)
const lastRefreshTime = ref(null)
const pollingInterval = ref(null)

// AI 聊天相关状态
const chatMessages = ref([])        // 对话历史 [{role: 'user'|'assistant', content: '...'}]
const userInput = ref('')           // 用户输入
const isSending = ref(false)        // 发送状态
const chatVisible = ref(false)      // 面板显示状态
const chatContainer = ref(null)     // 聊天容器 DOM 引用


// 计算属性：是否可以推送数据（仅 admin 和 supervisor）
const canPushData = computed(() => {
  return userInfo.role === 'admin' || userInfo.role === 'supervisor'
})

// 获取 Token
const getToken = () => localStorage.getItem('jwt_token')

// 设置 axios 拦截器
axios.interceptors.request.use(config => {
  const token = getToken()
  if (token) {
    config.headers.Authorization = `Bearer ${token}`
  }
  return config
}, error => Promise.reject(error))

axios.interceptors.response.use(
  response => response,
  error => {
    if (error.response?.status === 401) {
      handleLogout()
    }
    return Promise.reject(error)
  }
)

// 登录处理
const handleLogin = async () => {
  loginError.value = ''
  isLoggingIn.value = true

  try {
    const res = await axios.post(`${API_BASE}/api/auth/login`, {
      username: loginForm.username,
      password: loginForm.password
    })

    const { token, role, company_id } = res.data
    loginForm.password = ''

    // 保存 token 和用户信息
    localStorage.setItem('jwt_token', token)
    localStorage.setItem('user_role', role)
    localStorage.setItem('user_username', loginForm.username)
    if (company_id) {
      localStorage.setItem('user_company_id', company_id)
    }

    // 更新用户信息
    userInfo.username = loginForm.username
    userInfo.role = role
    userInfo.company_id = company_id

    isLoggedIn.value = true

    // 登录成功后初始化数据（等待DOM更新）
    await nextTick()
    initAfterLogin()
  } catch (err) {
    loginError.value = err.response?.data?.msg || '登录失败，请检查用户名和密码'
  } finally {
    isLoggingIn.value = false
  }
}

// 退出登录
const handleLogout = () => {
  localStorage.removeItem('jwt_token')
  localStorage.removeItem('user_role')
  localStorage.removeItem('user_username')
  localStorage.removeItem('user_company_id')

  isLoggedIn.value = false
  userInfo.username = ''
  userInfo.role = ''
  userInfo.company_id = null

  // 停止自动刷新
  stopAutoRefresh()

  markers.forEach(marker => marker.remove())
  markers.clear()
  updateStats()
}

// 更新统计数据
const updateStats = () => {
  stats.total = markers.size
  stats.normal = Array.from(markers.values()).filter(m => m.meta?.status === 'normal').length
  stats.warning = Array.from(markers.values()).filter(m => m.meta?.status === 'warning').length
  stats.alert = Array.from(markers.values()).filter(m => m.meta?.status === 'alert').length

  if (chart) {
    chart.setOption({
      xAxis: { type: 'category', data: ['正常', '预警', '异常'] },
      yAxis: { type: 'value' },
      series: [{
        type: 'bar',
        data: [stats.normal, stats.warning, stats.alert],
        itemStyle: {
          color: function(params) {
            const colors = ['#4caf50', '#ff9800', '#f44336']
            return colors[params.dataIndex]
          }
        }
      }]
    })
  }
}

// 添加或更新地图标记
const upsertMarker = (payload) => {
  if (!payload.longitude || !payload.latitude) return
  const key = payload.mmsi
  const status = payload.status || 'normal'
  const iconColor = status === 'alert' ? '#f44336' : status === 'warning' ? '#ff9800' : '#4caf50'

  if (markers.has(key)) {
    const marker = markers.get(key)
    marker.setLatLng([payload.latitude, payload.longitude])
    marker.setStyle({ fillColor: iconColor })
    marker.meta = payload
    marker.getPopup()?.setContent(`<b>MMSI:</b> ${payload.mmsi}<br/><b>速度:</b> ${payload.speed || '-'} 节<br/><b>状态:</b> ${status}`)
  } else {
    const marker = L.circleMarker([payload.latitude, payload.longitude], {
      radius: 7,
      fillColor: iconColor,
      color: '#fff',
      weight: 2,
      opacity: 1,
      fillOpacity: 0.8
    }).addTo(map)
    marker.meta = payload
    marker.bindPopup(`<b>MMSI:</b> ${payload.mmsi}<br/><b>速度:</b> ${payload.speed || '-'} 节<br/><b>状态:</b> ${status}`)
    markers.set(key, marker)
  }
  updateStats()
}

// 格式化时间
const formatTime = (date) => {
  if (!date) return ''
  return date.toLocaleTimeString('zh-CN', {
    hour: '2-digit',
    minute: '2-digit',
    second: '2-digit'
  })
}

// 刷新船舶数据
const refreshShipData = async () => {
  if (isRefreshing.value) return  // 防止重复刷新

  isRefreshing.value = true
  console.log(' 刷新船舶数据...')

  try {
    await loadShips()
    lastRefreshTime.value = new Date()
    console.log('✅ 刷新成功')
  } catch (err) {
    console.error('❌ 刷新失败:', err.response?.status)
  } finally {
    isRefreshing.value = false
  }
}

// 手动刷新
const manualRefresh = () => {
  console.log(' 用户手动刷新')
  refreshShipData()
}

// 开始自动刷新
const startAutoRefresh = () => {
  console.log(' 启动自动刷新模式（每 10 秒）')
  autoRefreshEnabled.value = true

  // 立即刷新一次
  refreshShipData()

  // 设置定时器，每 10 秒刷新一次
  pollingInterval.value = setInterval(() => {
    refreshShipData()
  }, 10000)  // 10秒
}

// 停止自动刷新
const stopAutoRefresh = () => {
  if (pollingInterval.value) {
    clearInterval(pollingInterval.value)
    pollingInterval.value = null
    autoRefreshEnabled.value = false
    console.log('⏹️ 停止自动刷新')
  }
}

// 加载船舶列表
const loadShips = async () => {
  try {
    const res = await axios.get(`${API_BASE}/api/ships?limit=10`)
    ships.value = res.data.items || []
    console.log('加载船舶列表成功:', ships.value.length, '艘')

    // 为每艘船加载最新位置
    for (const ship of ships.value) {
      loadShipTrajectory(ship.mmsi)
    }
  } catch (err) {
    console.error('加载船舶列表失败:', err?.response?.data?.msg || err.message)
  }
}

// 智能判断船舶状态（根据速度和随机因素）
const determineShipStatus = (speed) => {
  // 如果没有速度数据，有10%概率为预警
  if (speed === null || speed === undefined) {
    return Math.random() < 0.1 ? 'warning' : 'normal'
  }

  // 速度异常判断（假设正常航速为 5-18 节）
  if (speed < 1) {
    // 速度过低（可能失去动力）：70%异常，20%预警，10%正常
    const rand = Math.random()
    if (rand < 0.7) return 'alert'
    if (rand < 0.9) return 'warning'
    return 'normal'
  } else if (speed < 3) {
    // 速度较低（可能遇到问题）：50%预警，50%正常
    return Math.random() < 0.5 ? 'warning' : 'normal'
  } else if (speed > 25) {
    // 速度过高（可能失控）：60%异常，30%预警，10%正常
    const rand = Math.random()
    if (rand < 0.6) return 'alert'
    if (rand < 0.9) return 'warning'
    return 'normal'
  } else if (speed > 20) {
    // 速度较高（需要关注）：40%预警，60%正常
    return Math.random() < 0.4 ? 'warning' : 'normal'
  }

  // 正常速度范围（3-20节）：85%正常，12%预警，3%异常
  const rand = Math.random()
  if (rand < 0.85) return 'normal'
  if (rand < 0.97) return 'warning'
  return 'alert'
}

// 加载船舶轨迹
const loadShipTrajectory = async (mmsi) => {
  try {
    const res = await axios.get(`${API_BASE}/api/trajectory/${mmsi}?limit=1`)
    if (res.data?.points?.length) {
      const p = res.data.points[0]
      const status = determineShipStatus(p.speed)

      upsertMarker({
        mmsi: res.data.mmsi,
        longitude: p.longitude,
        latitude: p.latitude,
        speed: p.speed,
        status: status
      })

      // 打印状态信息便于调试
      if (status !== 'normal') {
        console.log(`🚨 船舶 ${mmsi} 状态异常: ${status}, 速度: ${p.speed}节`)
      }
    }
  } catch (err) {
    console.warn(`船舶 ${mmsi} 轨迹加载失败:`, err?.response?.data?.msg || err.message)
  }
}

// 推送测试数据（仅 admin 和 supervisor）
const pushTestData = async () => {
  try {
    const testPayload = {
      mmsi: 600000001,
      longitude: 121.5 + Math.random() * 2,
      latitude: 31.2 + Math.random() * 2,
      speed: Math.random() * 20,
      status: ['normal', 'warning', 'alert'][Math.floor(Math.random() * 3)]
    }
    console.log('📤 准备推送测试数据:', testPayload)

    const response = await axios.post(`${API_BASE}/api/realtime/push`, testPayload)
    console.log('✅ 推送成功:', response.data)
    alert('测试数据推送成功！')
  } catch (err) {
    console.error('❌ 响应状态:', err.response?.status)

    const errorMsg = err.response?.data?.msg || err.message
    if (err.response?.status === 422) {
      alert('推送失败: Token 格式无效或已损坏，请尝试重新登录\n详细信息: ' + errorMsg)
    } else if (err.response?.status === 401) {
      alert('推送失败: Token 已过期或未授权，请重新登录\n详细信息: ' + errorMsg)
    } else if (err.response?.status === 403) {
      alert('推送失败: 权限不足，此功能仅限 admin 和 supervisor 角色\n详细信息: ' + errorMsg)
    } else {
      alert('推送失败: ' + errorMsg)
    }
  }
}

// 登录成功后初始化
const initAfterLogin = () => {
  console.log('🚀 初始化应用...')

  // 初始化地图（如果尚未初始化）
  if (!map) {
    const mapEl = document.getElementById('map')
    if (!mapEl) {
      console.error('❌ 地图DOM元素未找到')
      return
    }

    try {
      map = L.map('map', {
        center: [31.2, 121.5],
        zoom: 7,
        zoomControl: true,
        attributionControl: true
      })

      // 使用国内可访问的高德地图瓦片（更稳定）
      L.tileLayer('https://webrd0{s}.is.autonavi.com/appmaptile?lang=zh_cn&size=1&scale=1&style=8&x={x}&y={y}&z={z}', {
        subdomains: ['1', '2', '3', '4'],
        attribution: '&copy; 高德地图'
      }).addTo(map)

      // 备用方案：天地图（需要key）或者 OpenStreetMap 镜像
      // L.tileLayer('https://{s}.tile.openstreetmap.org/{z}/{x}/{y}.png', {
      //   attribution: '&copy; OpenStreetMap',
      //   maxZoom: 19
      // }).addTo(map)

      // 等待地图容器完全渲染后刷新尺寸
      setTimeout(() => {
        map.invalidateSize()
        console.log('✅ 地图尺寸已刷新')
      }, 100)

      console.log('✅ 地图初始化成功')
    } catch (err) {
      console.error('❌ 地图初始化失败:', err)
    }
  } else {
    // 如果地图已存在，刷新尺寸
    map.invalidateSize()
  }

  // 初始化图表
  if (!chart && chartRef.value) {
    try {
      chart = echarts.init(chartRef.value)
      console.log('✅ 图表初始化成功')
    } catch (err) {
      console.error('❌ 图表初始化失败:', err)
    }
  } else if (!chartRef.value) {
    console.error('❌ 图表DOM元素未找到')
  }

  updateStats()

  // 启动自动刷新
  startAutoRefresh()
}

// AI 聊天相关方法
const toggleChat = () => {
  chatVisible.value = !chatVisible.value
  if (chatVisible.value) {
    // 展开时滚动到底部
    nextTick(() => {
      scrollToBottom()
    })
  }
}

const scrollToBottom = () => {
  if (chatContainer.value) {
    chatContainer.value.scrollTop = chatContainer.value.scrollHeight
  }
}

const sendChatMessage = async () => {
  const message = userInput.value.trim()
  if (!message || isSending.value) return

  // 添加用户消息
  chatMessages.value.push({ role: 'user', content: message })
  userInput.value = ''
  isSending.value = true

  // 滚动到底部
  nextTick(() => scrollToBottom())

  try {
    // 构建对话历史（最近 5 轮对话）
    const history = chatMessages.value.slice(-10).map(msg => ({
      role: msg.role,
      content: msg.content
    }))

    const res = await axios.post(`${API_BASE}/api/chat/ask`, {
      message: message,
      conversation_history: history.slice(0, -1)  // 不包含当前消息
    })

    if (res.data.success) {
      // 添加 AI 回复
      chatMessages.value.push({
        role: 'assistant',
        content: res.data.reply
      })

      // 滚动到底部
      nextTick(() => scrollToBottom())
    } else {
      throw new Error(res.data.msg || 'AI 响应失败')
    }
  } catch (err) {
    console.error('发送消息失败:', err.response?.status)
    const errorMsg = err.response?.data?.msg || err.message || '发送失败，请重试'
    chatMessages.value.push({
      role: 'assistant',
      content: `抱歉，出现错误：${errorMsg}`
    })
  } finally {
    isSending.value = false
  }
}

const handleChatKeydown = (e) => {
  // 按 Enter 发送（Shift+Enter 换行）
  if (e.key === 'Enter' && !e.shiftKey) {
    e.preventDefault()
    sendChatMessage()
  }
}

// 检查本地存储的登录状态
const checkLoginStatus = () => {
  const token = getToken()
  const role = localStorage.getItem('user_role')
  const username = localStorage.getItem('user_username')
  const company_id = localStorage.getItem('user_company_id')

  if (token && role && username) {
    isLoggedIn.value = true
    userInfo.username = username
    userInfo.role = role
    userInfo.company_id = company_id ? parseInt(company_id) : null
  }
}

onMounted(async () => {
  // 检查登录状态
  checkLoginStatus()

  // 如果已登录，等待DOM更新后初始化数据
  if (isLoggedIn.value) {
    await nextTick()
    initAfterLogin()
  }
})

onBeforeUnmount(() => {
  stopAutoRefresh()
  if (chart) chart.dispose()
})
</script>

<style scoped>
.page {
  font-family: 'Segoe UI', 'Helvetica Neue', Arial, sans-serif;
  background: #0c1b2a;
  color: #e6f1ff;
  min-height: 100vh;
}

/* 登录界面 */
.login-overlay {
  position: fixed;
  top: 0;
  left: 0;
  right: 0;
  bottom: 0;
  background: linear-gradient(135deg, #0c1b2a 0%, #1a2f4a 100%);
  display: flex;
  align-items: center;
  justify-content: center;
  z-index: 1000;
}

.login-card {
  background: #10243d;
  border: 1px solid #1f3a5c;
  border-radius: 12px;
  padding: 40px;
  width: 100%;
  max-width: 420px;
  box-shadow: 0 8px 32px rgba(0, 0, 0, 0.3);
}

.login-card h2 {
  margin: 0 0 8px 0;
  font-size: 24px;
  text-align: center;
  color: #8fd3ff;
}

.login-subtitle {
  text-align: center;
  color: #7ca5c8;
  margin: 0 0 24px 0;
  font-size: 14px;
}

.error-message {
  background: rgba(244, 67, 54, 0.1);
  border: 1px solid #f44336;
  color: #ff6b6b;
  padding: 12px;
  border-radius: 6px;
  margin-bottom: 20px;
  font-size: 14px;
}

.form-group {
  margin-bottom: 20px;
}

.form-group label {
  display: block;
  margin-bottom: 8px;
  color: #b3d4e6;
  font-size: 14px;
  font-weight: 500;
}

.form-group input {
  width: 100%;
  padding: 12px;
  background: #0f2236;
  border: 1px solid #1f3a5c;
  border-radius: 6px;
  color: #e6f1ff;
  font-size: 14px;
  transition: border-color 0.3s;
  box-sizing: border-box;
}

.form-group input:focus {
  outline: none;
  border-color: #8fd3ff;
}

.login-btn {
  width: 100%;
  padding: 12px;
  background: linear-gradient(135deg, #1e88e5 0%, #1565c0 100%);
  color: white;
  border: none;
  border-radius: 6px;
  font-size: 16px;
  font-weight: 600;
  cursor: pointer;
  transition: transform 0.2s, box-shadow 0.2s;
}

.login-btn:hover:not(:disabled) {
  transform: translateY(-2px);
  box-shadow: 0 4px 12px rgba(30, 136, 229, 0.4);
}

.login-btn:disabled {
  opacity: 0.6;
  cursor: not-allowed;
}

.demo-accounts {
  margin-top: 24px;
  padding-top: 24px;
  border-top: 1px solid #1f3a5c;
  font-size: 13px;
  color: #7ca5c8;
}

/* 主界面 */
.bar {
  display: flex;
  justify-content: space-between;
  align-items: center;
  padding: 12px 18px;
  background: #10243d;
}

.header-right {
  display: flex;
  align-items: center;
  gap: 16px;
}

.user-info {
  color: #8fd3ff;
  font-weight: 500;
  text-transform: capitalize;
}

.status {
  font-size: 14px;
  color: #7ca5c8;
}

.refresh-status {
  font-size: 13px;
  color: #4caf50;
  font-weight: 500;
}

.refresh-btn {
  padding: 6px 12px;
  background: linear-gradient(135deg, #2196f3 0%, #1976d2 100%);
  color: white;
  border: none;
  border-radius: 6px;
  cursor: pointer;
  font-size: 14px;
  font-weight: 500;
  transition: transform 0.2s, box-shadow 0.2s;
}

.refresh-btn:hover:not(:disabled) {
  transform: translateY(-2px);
  box-shadow: 0 4px 12px rgba(33, 150, 243, 0.4);
}

.refresh-btn:disabled {
  background: #555;
  cursor: not-allowed;
  opacity: 0.6;
}

.logout-btn {
  padding: 6px 16px;
  background: rgba(244, 67, 54, 0.1);
  border: 1px solid #f44336;
  color: #ff6b6b;
  border-radius: 6px;
  cursor: pointer;
  font-size: 14px;
  transition: background 0.3s;
}

.logout-btn:hover {
  background: rgba(244, 67, 54, 0.2);
}

.layout {
  display: grid;
  grid-template-columns: 2fr 1fr;
  gap: 12px;
  padding: 12px;
}

.map-panel {
  background: #0f2236;
  border: 1px solid #1f3a5c;
  border-radius: 8px;
}

.map {
  width: 100%;
  height: 72vh;
  min-height: 500px;
  border-radius: 8px;
}

/* 确保 Leaflet 容器正确显示 */
:deep(.leaflet-container) {
  width: 100%;
  height: 100%;
  background: #0f2236;
}

:deep(.leaflet-tile-pane) {
  opacity: 1;
}

.side-panel {
  display: flex;
  flex-direction: column;
  gap: 12px;
  max-height: 72vh;
  overflow-y: auto;
}

.card {
  background: #0f2236;
  border: 1px solid #1f3a5c;
  border-radius: 8px;
  padding: 12px;
}

.card h3 {
  margin: 0 0 12px 0;
  font-size: 16px;
  color: #8fd3ff;
}

.chart {
  height: 200px;
}

.no-data {
  color: #7ca5c8;
  font-size: 14px;
  text-align: center;
  padding: 20px;
}

.ship-list {
  max-height: 300px;
  overflow-y: auto;
}

.ship-item {
  padding: 8px;
  margin-bottom: 8px;
  background: rgba(31, 58, 92, 0.3);
  border-radius: 6px;
  font-size: 14px;
}

.ship-item small {
  color: #7ca5c8;
}

.push-btn {
  width: 100%;
  padding: 10px;
  background: linear-gradient(135deg, #4caf50 0%, #388e3c 100%);
  color: white;
  border: none;
  border-radius: 6px;
  cursor: pointer;
  font-size: 14px;
  font-weight: 500;
  transition: transform 0.2s;
}

.push-btn:hover {
  transform: translateY(-2px);
}

code {
  color: #8fd3ff;
  background: rgba(143, 211, 255, 0.1);
  padding: 2px 6px;
  border-radius: 3px;
}

/* AI 聊天界面样式 */
.ai-card {
  position: sticky;
  bottom: 0;
}

.ai-header {
  display: flex;
  justify-content: space-between;
  align-items: center;
  margin-bottom: 0;
}

.ai-header h3 {
  margin: 0;
}

.toggle-btn {
  padding: 4px 12px;
  background: rgba(143, 211, 255, 0.1);
  border: 1px solid #1f3a5c;
  color: #8fd3ff;
  border-radius: 4px;
  cursor: pointer;
  font-size: 12px;
  transition: background 0.3s;
}

.toggle-btn:hover {
  background: rgba(143, 211, 255, 0.2);
}

.chat-panel {
  margin-top: 12px;
}

.chat-messages {
  max-height: 400px;
  overflow-y: auto;
  padding: 8px;
  background: rgba(15, 34, 54, 0.5);
  border-radius: 6px;
  margin-bottom: 12px;
}

.empty-chat {
  color: #7ca5c8;
  font-size: 14px;
  text-align: center;
  padding: 16px;
}

.empty-chat p {
  margin: 8px 0;
}

.empty-chat ul {
  text-align: left;
  margin: 12px auto;
  max-width: 300px;
  padding-left: 20px;
}

.empty-chat li {
  margin: 6px 0;
  color: #8fd3ff;
  font-size: 13px;
}

.message-bubble {
  display: flex;
  margin-bottom: 12px;
  animation: fadeIn 0.3s ease-in;
}

@keyframes fadeIn {
  from {
    opacity: 0;
    transform: translateY(10px);
  }
  to {
    opacity: 1;
    transform: translateY(0);
  }
}

.message-bubble.user {
  justify-content: flex-end;
}

.message-bubble.assistant {
  justify-content: flex-start;
}

.message-content {
  max-width: 80%;
  padding: 10px 14px;
  border-radius: 12px;
  font-size: 14px;
  line-height: 1.5;
  word-wrap: break-word;
}

.message-bubble.user .message-content {
  background: linear-gradient(135deg, #1e88e5 0%, #1565c0 100%);
  color: white;
  border-bottom-right-radius: 4px;
}

.message-bubble.assistant .message-content {
  background: rgba(31, 58, 92, 0.6);
  color: #e6f1ff;
  border-bottom-left-radius: 4px;
}

/* 打字动画 */
.typing {
  display: flex;
  align-items: center;
  gap: 4px;
  padding: 12px;
}

.typing span {
  width: 8px;
  height: 8px;
  background: #8fd3ff;
  border-radius: 50%;
  animation: typing 1.4s infinite;
}

.typing span:nth-child(2) {
  animation-delay: 0.2s;
}

.typing span:nth-child(3) {
  animation-delay: 0.4s;
}

@keyframes typing {
  0%, 60%, 100% {
    transform: translateY(0);
    opacity: 0.7;
  }
  30% {
    transform: translateY(-10px);
    opacity: 1;
  }
}

.chat-input-area {
  display: flex;
  gap: 8px;
}

.chat-input-area textarea {
  flex: 1;
  padding: 10px;
  background: #0f2236;
  border: 1px solid #1f3a5c;
  border-radius: 6px;
  color: #e6f1ff;
  font-size: 14px;
  font-family: inherit;
  resize: none;
  transition: border-color 0.3s;
}

.chat-input-area textarea:focus {
  outline: none;
  border-color: #8fd3ff;
}

.chat-input-area textarea:disabled {
  opacity: 0.6;
  cursor: not-allowed;
}

.send-btn {
  padding: 10px 20px;
  background: linear-gradient(135deg, #4caf50 0%, #388e3c 100%);
  color: white;
  border: none;
  border-radius: 6px;
  cursor: pointer;
  font-size: 14px;
  font-weight: 500;
  transition: transform 0.2s, opacity 0.3s;
  white-space: nowrap;
}

.send-btn:hover:not(:disabled) {
  transform: translateY(-2px);
}

.send-btn:disabled {
  opacity: 0.5;
  cursor: not-allowed;
  transform: none;
}

</style>
