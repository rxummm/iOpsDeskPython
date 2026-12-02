<template>
  <div class="rich-editor">
    <Toolbar :editor="editorRef" :default-config="toolbarConfig" :mode="mode" />
    <Editor
      v-model="html"
      :default-config="editorConfig"
      :mode="mode"
      @on-created="handleCreated"
    />
  </div>
</template>

<script setup>
import { shallowRef, computed, onBeforeUnmount } from 'vue'
import { useI18n } from 'vue-i18n'
import { Editor, Toolbar } from '@wangeditor/editor-for-vue'

const props = defineProps({
  modelValue: { type: String, default: '' },
  mode: { type: String, default: 'default' },
})
const emit = defineEmits(['update:modelValue'])

const { t } = useI18n()
const editorRef = shallowRef(null)

const html = computed({
  get: () => props.modelValue,
  set: (value) => emit('update:modelValue', value),
})

const toolbarConfig = {}
const editorConfig = computed(() => ({
  placeholder: t('richEditor.placeholder'),
  MENU_CONF: {},
}))

function handleCreated(editor) {
  editorRef.value = editor
}

onBeforeUnmount(() => {
  editorRef.value?.destroy()
})
</script>