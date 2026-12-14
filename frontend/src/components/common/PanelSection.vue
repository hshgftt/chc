<script setup lang="ts">
import { ref, watch } from 'vue'

const props = withDefaults(
  defineProps<{
    title: string
    tag?: string
    defaultOpen?: boolean
    modelValue?: boolean
    flush?: boolean
    anchorId?: string
  }>(),
  {
    // 必须显式给 undefined 默认值：否则 Vue 会把未传的 Boolean prop 强转为 false
    tag: undefined,
    defaultOpen: undefined,
    modelValue: undefined,
    flush: false,
    anchorId: undefined,
  },
)
const emit = defineEmits<{ (e: 'update:modelValue', v: boolean): void }>()

const open = ref(props.modelValue ?? props.defaultOpen ?? true)

watch(
  () => props.modelValue,
  (v) => {
    if (v !== undefined) open.value = v
  },
)

function toggle() {
  open.value = !open.value
  emit('update:modelValue', open.value)
}
</script>

<template>
  <section class="panel" :class="{ open }" :id="anchorId">
    <div class="panel-head" @click="toggle">
      <span class="panel-arrow" :style="{ transform: open ? 'rotate(90deg)' : 'none' }">▶</span>
      <span class="panel-title">{{ title }}</span>
      <span v-if="tag" class="panel-tag">{{ tag }}</span>
      <span style="flex: 1"></span>
      <slot name="extra" />
    </div>
    <div v-show="open" class="panel-body" :class="{ flush }">
      <slot />
    </div>
  </section>
</template>
