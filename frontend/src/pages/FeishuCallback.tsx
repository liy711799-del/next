import { useEffect, useRef } from 'react'
import { useNavigate, useSearchParams } from 'react-router-dom'

import { parseTokenFields } from '@/api/authSession'
import { establishSessionUser, setAuthToken } from '@/api/client'
import { useAuth } from '@/store/auth'

function parseOAuthCallbackTokens(searchParams: URLSearchParams) {
  const expiresInRaw = searchParams.get('expiresIn') ?? searchParams.get('expires_in')
  const expiresIn = expiresInRaw != null ? Number(expiresInRaw) : null
  return parseTokenFields({
    accessToken: searchParams.get('accessToken') ?? searchParams.get('access_token') ?? '',
    refreshToken: searchParams.get('refreshToken') ?? searchParams.get('refresh_token') ?? undefined,
    expiresIn: Number.isFinite(expiresIn) ? expiresIn : undefined,
  })
}

export function FeishuCallback() {
  const navigate = useNavigate()
  const [searchParams] = useSearchParams()
  const { setSession } = useAuth()
  const processedRef = useRef(false)

  useEffect(() => {
    if (processedRef.current) return
    processedRef.current = true

    const error = searchParams.get('error')
    if (error) {
      navigate(`/login?feishu_error=${encodeURIComponent(error)}`, { replace: true })
      return
    }

    const parsed = parseOAuthCallbackTokens(searchParams)
    if (!parsed?.accessToken) {
      navigate('/login?feishu_error=missing_token', { replace: true })
      return
    }

    const finalize = async () => {
      try {
        const user = await establishSessionUser(parsed.accessToken)
        setSession(parsed.accessToken, user, parsed)
        navigate('/', { replace: true })
      } catch {
        setAuthToken(null)
        navigate('/login?feishu_error=me_failed', { replace: true })
      }
    }

    void finalize()
  }, [searchParams, navigate, setSession])

  return (
    <div className="min-h-screen flex flex-col items-center justify-center gap-4 text-muted-foreground">
      <svg
        className="animate-spin"
        xmlns="http://www.w3.org/2000/svg"
        width="24"
        height="24"
        viewBox="0 0 24 24"
        fill="none"
        stroke="currentColor"
        strokeWidth="2"
        strokeLinecap="round"
        strokeLinejoin="round"
      >
        <path d="M21 12a9 9 0 1 1-6.219-8.56" />
      </svg>
      <span className="text-sm">正在完成飞书登录…</span>
    </div>
  )
}
