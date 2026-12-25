import { forwardRef, useId, useImperativeHandle, useLayoutEffect, useRef, useState, type ComponentPropsWithoutRef } from 'react'
import { ApiError } from '@/api/client'
import { hiddenCharacters, validEmail } from '@/lib/validation'

type Control = HTMLInputElement | HTMLSelectElement | HTMLTextAreaElement
type Props = ComponentPropsWithoutRef<'form'> & { error?: unknown }
const limits: Record<string, number> = { name: 128, username: 128, reason: 4096, serial: 128, package_name: 255, certificate_sha256: 64 }

function controls(form: HTMLFormElement): Control[] {
  return [...form.elements].filter((item): item is Control =>
    (item instanceof HTMLInputElement || item instanceof HTMLTextAreaElement || item instanceof HTMLSelectElement)
    && !item.disabled && !item.closest('fieldset[disabled]') && !('readOnly' in item && item.readOnly))
}

function check(control: Control, form: HTMLFormElement): string {
  const raw = control.value
  const value = raw.trim()
  const name = control.name
  const secret = control instanceof HTMLInputElement && (control.type === 'password' || control.autocomplete.includes('password'))
  const length = secret ? raw.length : value.length
  if (control instanceof HTMLInputElement && control.type === 'checkbox') return control.required && !control.checked ? 'Vui lòng xác nhận mục này.' : ''
  if (control.required && !value) return name === 'reason' ? 'Nhập lý do.' : 'Vui lòng nhập hoặc chọn thông tin này.'
  if (!value) return ''
  if (!secret && hiddenCharacters.test(value)) return 'Không dùng ký tự điều khiển hoặc ký tự ẩn.'
  if (['confirmation', 'confirm_password'].includes(name)) {
    const original = form.elements.namedItem('new_password') ?? form.elements.namedItem('password')
    if (original instanceof HTMLInputElement && raw !== original.value) return 'Mật khẩu xác nhận không khớp.'
  }
  const max = 'maxLength' in control && control.maxLength >= 0 ? control.maxLength : limits[name]
  const min = 'minLength' in control ? control.minLength : -1
  if (min > 0 && length < min) return `Nhập ít nhất ${min} ký tự.`
  if (max && length > max) return `Tối đa ${max} ký tự.`
  if (control instanceof HTMLInputElement) {
    if (control.type === 'number') {
      if (!/^\d+$/.test(raw) || !Number.isSafeInteger(Number(raw))) return 'Nhập số nguyên hợp lệ.'
      if (control.min && Number(raw) < Number(control.min)) return `Giá trị phải từ ${control.min} trở lên.`
      if (control.max && Number(raw) > Number(control.max)) return `Giá trị tối đa là ${control.max}.`
    }
    if (control.type === 'email' && !validEmail(value)) return 'Email không hợp lệ, ví dụ ten@congty.vn.'
    if (control.pattern && !new RegExp(`^(?:${control.pattern})$`, 'u').test(secret ? raw : value)) return {
      username: 'Chỉ dùng chữ không dấu, số và dấu . _ -; bắt đầu bằng chữ hoặc số.',
      package_name: 'Package chưa hợp lệ, ví dụ com.congty.ungdung.',
      certificate_sha256: 'Nhập đúng 64 ký tự hex (0–9, a–f).',
      serial: 'Serial chưa hợp lệ, ví dụ emulator-5554.',
    }[name] ?? 'Dữ liệu chưa đúng định dạng yêu cầu.'
    if (control.validity.badInput || control.validity.typeMismatch) return 'Dữ liệu chưa đúng định dạng yêu cầu.'
    if (control.dataset.expected !== undefined && raw !== control.dataset.expected) return 'Nhập đúng tên tài khoản để xác nhận.'
  }
  return ''
}

/** Inline native constraints for simple forms; RHF forms keep their own resolver. */
export const ValidatedForm = forwardRef<HTMLFormElement, Props>(function ValidatedForm({ error, onSubmit, onBlurCapture, onInputCapture, children, ...props }, ref) {
  const id = useId()
  const form = useRef<HTMLFormElement>(null)
  useImperativeHandle(ref, () => form.current!)
  const [issues, setIssues] = useState<Record<string, string>>({})
  const [dismissed, setDismissed] = useState<string[]>([])
  const focus = useRef(false)
  const previousError = useRef<unknown>()
  useLayoutEffect(() => {
    const element = form.current
    if (!element) return
    const all = { ...issues }
    if (error && error instanceof ApiError) for (const issue of error.fieldErrors) {
      const target = controls(element).find((control) => control.name === issue.field || issue.field.endsWith('.' + control.name))
      if (target && !dismissed.includes(target.name)) all[target.name] = issue.message
    }
    const cleanup: (() => void)[] = []
    let first: Control | undefined
    for (const control of controls(element)) {
      const message = all[control.name || control.id]
      if (!message) continue
      first ??= control
      // Field/RHF already renders a server error: preserve it instead of duplicating.
      if (control.getAttribute('aria-invalid') === 'true') continue
      const node = document.createElement('span')
      node.className = 'mt-1 block basis-full text-sm text-danger'
      node.id = `validation-${id}-${control.name || control.id}`
      node.setAttribute('role', 'alert')
      node.textContent = message
      const invalid = control.getAttribute('aria-invalid')
      const described = control.getAttribute('aria-describedby')
      const ariaLabel = control.getAttribute('aria-label')
      control.setAttribute('aria-invalid', 'true')
      control.setAttribute('aria-describedby', [described, node.id].filter(Boolean).join(' '))
      const label = control.closest('label')
      if (label) {
        if (!ariaLabel) control.setAttribute('aria-label', label.textContent?.trim() ?? '')
        label.append(node)
      }
      else control.insertAdjacentElement('afterend', node)
      cleanup.push(() => {
        node.remove()
        if (invalid === null) control.removeAttribute('aria-invalid'); else control.setAttribute('aria-invalid', invalid)
        if (described === null) control.removeAttribute('aria-describedby'); else control.setAttribute('aria-describedby', described)
        if (ariaLabel === null) control.removeAttribute('aria-label'); else control.setAttribute('aria-label', ariaLabel)
      })
    }
    if (focus.current || error && previousError.current !== error) first?.focus()
    previousError.current = error
    focus.current = false
    return () => cleanup.forEach((remove) => remove())
  }, [issues, error, dismissed, id])
  return <form {...props} ref={form} noValidate onBlurCapture={(event) => {
    onBlurCapture?.(event)
    const target = event.target
    if (target instanceof HTMLInputElement || target instanceof HTMLSelectElement || target instanceof HTMLTextAreaElement) {
      const message = check(target, event.currentTarget)
      setIssues((previous) => ({ ...previous, [target.name || target.id]: message }))
    }
  }} onInputCapture={(event) => {
    onInputCapture?.(event)
    const target = event.target
    if (target instanceof HTMLInputElement || target instanceof HTMLSelectElement || target instanceof HTMLTextAreaElement) {
      setIssues((previous) => ({ ...previous, [target.name || target.id]: '' }))
      setDismissed((previous) => previous.includes(target.name) ? previous : [...previous, target.name])
    }
  }} onSubmit={(event) => {
    const element = event.currentTarget
    const next = Object.fromEntries(controls(element).map((control) => [control.name || control.id, check(control, element)]).filter(([, value]) => value))
    setDismissed([])
    setIssues(next)
    if (Object.keys(next).length) { event.preventDefault(); focus.current = true; return }
    onSubmit?.(event)
  }}>{children}</form>
})
