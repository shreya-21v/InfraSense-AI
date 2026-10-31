import type { ReactNode } from 'react'

type Props = {
  tone?: 'info' | 'warn' | 'error' | 'ok'
  title: string
  children?: ReactNode
}

const styles = {
  info: 'border-sky-800 bg-sky-950/50 text-sky-100',
  warn: 'border-amber-800 bg-amber-950/40 text-amber-100',
  error: 'border-red-800 bg-red-950/40 text-red-100',
  ok: 'border-teal-800 bg-teal-950/40 text-teal-100',
}

export function StatusBanner({ tone = 'info', title, children }: Props) {
  return (
    <div className={`rounded-xl border px-4 py-3 text-sm ${styles[tone]}`}>
      <p className="font-medium">{title}</p>
      {children ? <p className="mt-1 text-xs leading-5 opacity-90">{children}</p> : null}
    </div>
  )
}
