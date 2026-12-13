<template>
  <div class="login-page">
    <el-card class="login-card">
      <template #header>
        <div class="login-title">{{ t('login.title') }}</div>
      </template>

      <el-form ref="formRef" :model="form" :rules="rules" label-width="72px" @submit.prevent="submit">
        <el-form-item :label="t('login.server')" prop="server">
          <el-select
            v-model="form.server"
            :loading="serverStore.loading"
            :placeholder="t('login.serverPlaceholder')"
            style="width: 100%"
          >
            <el-option
              v-for="server in serverStore.servers"
              :key="server"
              :label="server"
              :value="server"
            />
          </el-select>
        </el-form-item>
        <el-form-item :label="t('login.username')" prop="username">
          <el-input v-model="form.username" autocomplete="username" :placeholder="t('login.usernamePlaceholder')" />
        </el-form-item>
        <el-form-item :label="t('login.password')" prop="password">
          <el-input
            v-model="form.password"
            type="password"
            show-password
            autocomplete="current-password"
            :placeholder="t('login.passwordPlaceholder')"
            @keyup.enter="submit"
          />
        </el-form-item>
        <el-form-item>
          <el-button type="primary" :loading="loading" @click="submit">{{ t('login.submit') }}</el-button>
        </el-form-item>
      </el-form>
      <div class="login-tip">{{ t('login.tip') }}</div>
    </el-card>
  </div>
</template>

<script setup>
import { onMounted, reactive, ref } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { useI18n } from 'vue-i18n'
import { ElMessage } from 'element-plus'
import { login } from '../api/auth'
import { useMenuStore } from '../stores/menu'
import { useServerStore } from '../stores/server'
import { showError, showWarning } from '../utils/response'

const route = useRoute()
const router = useRouter()
const { t } = useI18n()
const menuStore = useMenuStore()
const serverStore = useServerStore()

const formRef = ref(null)
const loading = ref(false)
const form = reactive({ server: '', username: '', password: '' })

const rules = {
  server: [{ required: true, message: t('login.serverRequired'), trigger: 'change' }],
  username: [{ required: true, message: t('login.usernameRequired'), trigger: 'blur' }],
  password: [{ required: true, message: t('login.passwordRequired'), trigger: 'blur' }],
}

onMounted(async () => {
  try {
    const data = await serverStore.fetchOptions()
    // 从顶栏「切换服务器」跳来时带上 ?server=：优先选中它，否则用后端默认机
    const requested = typeof route.query.server === 'string' ? route.query.server.toUpperCase() : ''
    form.server = serverStore.servers.includes(requested)
      ? requested
      : (data.current || serverStore.servers[0] || '')
  } catch (e) {
    showWarning(e, 'login.fetchServersFailed')
  }
})

async function submit() {
  const valid = await formRef.value?.validate().catch(() => false)
  if (!valid) return

  loading.value = true
  try {
    await login({ username: form.username, password: form.password, server: form.server })
    // 会话锁定在所选服务器：刷新菜单以拿到那台的整套权限
    await menuStore.fetchMenus()
    await serverStore.fetchServers().catch(() => {})
    ElMessage.success(t('login.success'))

    const redirect = route.query.redirect
    router.replace(
      typeof redirect === 'string' && redirect.startsWith('/') ? redirect : '/',
    )
  } catch (e) {
    showError(e, 'login.failed')
  } finally {
    loading.value = false
  }
}
</script>

<style scoped>
.login-tip {
  margin-top: 8px;
  font-size: 12px;
  color: var(--app-text-secondary, #909399);
  text-align: center;
}
</style>