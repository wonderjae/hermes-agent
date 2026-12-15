import './plan-limit.css'

import { useCallback, useEffect } from 'react'
import { useInRouterContext, useNavigate } from 'react-router'

import { requestModelMenuToggle } from '@/app/chat/composer/focus'
import { SETTINGS_ROUTE } from '@/app/routes'
import { useFreePlanLimitCard, useFreePlanLimitStrip } from '@/components/assistant-ui/thread/use-free-plan-limit'
import { composerFill, composerSurfaceRing } from '@/components/chat/composer-dock'
import { usePaneVisible } from '@/components/pane-shell/pane-visibility'
import { Button } from '@/components/ui/button'
import { SquareAlertIcon } from '@/components/ui/square-alert'
import { useI18n } from '@/i18n'
import type { ErrorSurface } from '@/lib/error-surface'
import { recordFreePlanLimitShown, recordFreePlanPlansClick } from '@/lib/free-plan-upgrade'
import { CreditCard } from '@/lib/icons'
import { fmtClock } from '@/lib/time'
import { cn } from '@/lib/utils'

function resetClock(surface: ErrorSurface): string | null {
  const date = surface.resetsAt ? new Date(surface.resetsAt * 1000) : null

  return date && Number.isFinite(date.getTime()) ? fmtClock.format(date) : null
}

interface OwnModelButtonProps {
  checkActiveOwner: () => boolean
  strip?: boolean
}

function OwnModelButton(props: OwnModelButtonProps) {
  // Embedded panes render threads without a router. Hooks cannot be conditional,
  // so the navigate() call lives in the child that only mounts inside one.
  if (!useInRouterContext()) {
    return <OwnModelAction {...props} navigate={null} />
  }

  return <OwnModelInRouter {...props} />
}

function OwnModelInRouter(props: OwnModelButtonProps) {
  const navigate = useNavigate()

  return <OwnModelAction {...props} navigate={navigate} />
}

function OwnModelAction({
  checkActiveOwner,
  navigate,
  strip
}: OwnModelButtonProps & { navigate: ((to: string) => unknown) | null }) {
  const { t } = useI18n()
  const open = useCallback(() => {
    if (checkActiveOwner()) {
      recordFreePlanPlansClick()
    }

    if (!requestModelMenuToggle() && navigate) {
      void navigate(`${SETTINGS_ROUTE}?tab=config:model`)
    }
  }, [checkActiveOwner, navigate])

  return (
    <Button
      className={strip ? 'free-plan-limit-link text-sm' : 'free-plan-limit-primary'}
      onClick={open}
      size={strip ? 'inline' : 'sm'}
      type="button"
      variant={strip ? 'link' : 'default'}
    >
      {t.freePlanLimit.viewPlans}
    </Button>
  )
}

export function FreePlanLimitCard({ surface }: { surface: ErrorSurface }) {
  const { t } = useI18n()
  const copy = t.freePlanLimit
  const { phase, canQueue, isActiveOwner, checkActiveOwner, queue, cancel, retry } = useFreePlanLimitCard(surface)
  const visible = usePaneVisible()
  const blocked = phase === 'blocked' || phase === 'queued'

  useEffect(() => {
    if (!visible || !isActiveOwner || !blocked) {
      return
    }

    const recordWhenVisible = () => {
      if (document.visibilityState === 'visible' && checkActiveOwner()) {
        recordFreePlanLimitShown(surface)
      }
    }

    recordWhenVisible()
    document.addEventListener('visibilitychange', recordWhenVisible)

    return () => document.removeEventListener('visibilitychange', recordWhenVisible)
  }, [blocked, checkActiveOwner, isActiveOwner, surface, visible])

  if (phase === 'offer') {
    return (
      <div className="flex flex-col items-start gap-1.5">
        <p role="status">{copy.welcomeBack}</p>
        <Button onClick={retry} size="inline" type="button" variant="textStrong">
          {copy.sendPrompt}
        </Button>
      </div>
    )
  }

  const time = resetClock(surface)

  return (
    <div className="aui-error-card free-plan-limit-card" role={blocked ? 'alert' : undefined}>
      <div className="aui-error-card-head">
        <SquareAlertIcon className="aui-error-card-icon" />
        <div className="aui-error-card-text">
          <div className="aui-error-card-title">{copy.title}</div>
          <p className="aui-error-card-body">{copy.body(time)}</p>
        </div>
      </div>
      {blocked && (
        <div className="aui-error-card-row">
          <div className="flex flex-wrap items-center gap-x-5 gap-y-1.5">
            <OwnModelButton checkActiveOwner={checkActiveOwner} />
            {phase === 'queued' && time ? (
              <span className="font-medium text-(--ui-text-secondary)">
                <span role="status">{copy.sendsAt(time)}</span>
                {' · '}
                <Button
                  className="text-[13px] text-inherit underline"
                  onClick={cancel}
                  size="inline"
                  type="button"
                  variant="text"
                >
                  {t.common.cancel}
                </Button>
              </span>
            ) : canQueue && time ? (
              <Button
                className="text-[13px] text-(--ui-text-secondary)"
                onClick={queue}
                size="inline"
                type="button"
                variant="text"
              >
                {copy.sendWhenResets}
              </Button>
            ) : null}
          </div>
        </div>
      )}
    </div>
  )
}

/** A billing blocker remains visible even when the user folds the ordinary status drawer. */
export function FreePlanLimitStrip({ sessionId }: { sessionId: string | null }) {
  const limit = useFreePlanLimitStrip(sessionId)
  const { t } = useI18n()

  if (!limit) {
    return null
  }

  return (
    <div
      className={cn(
        'free-plan-limit-strip mx-[5px] mb-0.5 flex min-h-9 flex-wrap items-center justify-between gap-x-3 gap-y-1 rounded-[10px] px-5 py-1 text-sm text-foreground',
        composerFill,
        composerSurfaceRing
      )}
    >
      <span className="flex min-w-0 items-center gap-2">
        <CreditCard aria-hidden className="size-4 shrink-0 text-(--ui-text-secondary)" />
        <span>{t.freePlanLimit.status(resetClock(limit.surface))}</span>
      </span>
      <OwnModelButton checkActiveOwner={limit.checkActiveOwner} strip />
    </div>
  )
}
