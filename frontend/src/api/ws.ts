// Reconnecting WebSocket client with simple event-bus API.

// NOTE: This class is intentionally NOT a Vue reactive object. We do not
// import `ref` from 'vue' here because class-field initializers run
// outside the setup() context, where `ref()` does not return a reactive
// proxy. The previous implementation declared `status = ref('idle')` as
// a class field, which produced a `{ value: 'idle' }` plain object — and
// then somewhere in the unmount path a Vue Proxy intercept ended up
// overwriting the slot with a raw string `'open'`, so the next
// `setStatus()` call tried to do `string.value = 'closing'` and threw
// "Cannot create property 'value' on string 'open'". Using a plain
// object here sidesteps that whole class of issue.

export type WsStatus = 'idle' | 'connecting' | 'open' | 'closing' | 'closed' | 'error'

type Handler = (msg: Record<string, unknown>) => void

export class WsClient {
  private url: string
  private ws: WebSocket | null = null
  private handlers: Map<string, Set<Handler>> = new Map()
  private statusListeners: Set<(s: WsStatus) => void> = new Set()
  private reconnectAttempt = 0
  private maxReconnectDelay = 15_000
  private heartbeatTimer: number | null = null
  private destroyed = false

  // Plain mutable cell — same shape as a Ref but without Vue's reactivity.
  // Consumers that want reactivity should wrap it themselves (e.g.
  // `const status = computed(() => client.status.value)`).
  readonly status: { value: WsStatus } = { value: 'idle' }

  constructor(url: string) {
    this.url = url
  }

  connect(): void {
    if (this.destroyed) return
    if (this.ws && (this.ws.readyState === WebSocket.OPEN || this.ws.readyState === WebSocket.CONNECTING)) {
      return
    }
    this.setStatus('connecting')
    try {
      this.ws = new WebSocket(this.url)
    } catch (e) {
      this.setStatus('error')
      this.scheduleReconnect()
      return
    }

    this.ws.onopen = () => {
      this.reconnectAttempt = 0
      this.setStatus('open')
      this.send({ type: 'hello' })
      this.startHeartbeat()
    }
    this.ws.onmessage = (ev) => {
      try {
        const msg = JSON.parse(ev.data)
        const t = msg?.type
        if (typeof t === 'string') {
          const set = this.handlers.get(t)
          if (set) for (const h of set) h(msg)
          // also fire wildcard
          const all = this.handlers.get('*')
          if (all) for (const h of all) h(msg)
        }
      } catch {
        // ignore
      }
    }
    this.ws.onerror = () => {
      this.setStatus('error')
    }
    this.ws.onclose = () => {
      this.stopHeartbeat()
      this.setStatus('closed')
      if (!this.destroyed) this.scheduleReconnect()
    }
  }

  private scheduleReconnect(): void {
    this.reconnectAttempt += 1
    const delay = Math.min(1000 * 2 ** (this.reconnectAttempt - 1), this.maxReconnectDelay)
    window.setTimeout(() => this.connect(), delay)
  }

  private startHeartbeat(): void {
    this.stopHeartbeat()
    this.heartbeatTimer = window.setInterval(() => {
      this.send({ type: 'hello', ts: Date.now() })
    }, 20_000)
  }
  private stopHeartbeat(): void {
    if (this.heartbeatTimer != null) {
      window.clearInterval(this.heartbeatTimer)
      this.heartbeatTimer = null
    }
  }

  send(payload: Record<string, unknown>): void {
    if (this.ws && this.ws.readyState === WebSocket.OPEN) {
      this.ws.send(JSON.stringify(payload))
    }
  }

  on(type: string, handler: Handler): () => void {
    if (!this.handlers.has(type)) this.handlers.set(type, new Set())
    this.handlers.get(type)!.add(handler)
    return () => this.handlers.get(type)?.delete(handler)
  }

  onStatus(handler: (s: WsStatus) => void): () => void {
    this.statusListeners.add(handler)
    handler(this.status.value)
    return () => this.statusListeners.delete(handler)
  }

  private setStatus(s: WsStatus): void {
    this.status.value = s
    for (const cb of this.statusListeners) cb(s)
  }

  close(): void {
    this.destroyed = true
    this.stopHeartbeat()
    if (this.ws) {
      this.setStatus('closing')
      try { this.ws.close() } catch { /* noop */ }
      this.ws = null
    }
  }
}
