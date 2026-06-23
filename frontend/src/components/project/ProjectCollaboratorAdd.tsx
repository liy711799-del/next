import { useCallback, useRef, useState } from 'react'

import { Loader2, UserPlus } from 'lucide-react'

import { api, type TenantUser } from '@/api/client'
import { FormSearchSelect, type FormSearchSelectOption } from '@/components/FormSearchSelect'

export interface ProjectCollaboratorAddProps {
  /** 区块标题，新建项目弹窗使用「添加成员」 */
  label?: string
  tenantId: string
  disabled?: boolean
  /** 已在协作列表中的 member_id（用于禁用重复添加） */
  existingMemberIds: readonly string[]
  /** 选中候选人后的回调（编辑弹窗内调 API，新建弹窗内写入本地列表） */
  onAdd: (user: TenantUser) => void | Promise<void>
  /** 正在添加的成员 id，用于选项行 loading */
  addingMemberId?: string | null
}

/**
 * 按姓名/账号搜索租户成员并添加为项目协作人。
 */
export const ProjectCollaboratorAdd = ({
  label = '添加成员',
  tenantId,
  disabled = false,
  existingMemberIds,
  onAdd,
  addingMemberId = null,
}: ProjectCollaboratorAddProps) => {
  const [candidates, setCandidates] = useState<TenantUser[]>([])
  const [searchLoading, setSearchLoading] = useState(false)
  const searchRequestIdRef = useRef(0)

  const handleSearchCollaborators = useCallback(
    (keyword: string) => {
      if (!tenantId || !keyword) {
        setCandidates([])
        setSearchLoading(false)
        return
      }
      const requestId = searchRequestIdRef.current + 1
      searchRequestIdRef.current = requestId
      setSearchLoading(true)
      api
        .searchTenantUsers({ tenantId, keyword, pageSize: 10 })
        .then((res) => {
          if (requestId !== searchRequestIdRef.current) return
          setCandidates(res.items)
        })
        .catch(() => {
          if (requestId !== searchRequestIdRef.current) return
          setCandidates([])
        })
        .finally(() => {
          if (requestId !== searchRequestIdRef.current) return
          setSearchLoading(false)
        })
    },
    [tenantId],
  )

  const collaboratorOptions: FormSearchSelectOption<TenantUser>[] = candidates.map((u) => {
    const alreadyAdded = existingMemberIds.includes(u.member_id)
    return {
      value: u.member_id,
      label: u.display_name || u.account,
      description: u.account,
      disabled: alreadyAdded || addingMemberId !== null,
      disabledHint: alreadyAdded ? '已添加' : undefined,
      data: u,
    }
  })

  if (!tenantId) {
    return (
      <p className="text-[10px] text-muted-foreground/40">（获取不到租户信息，无法搜索成员）</p>
    )
  }

  return (
    <div>
      <div className="mb-2 text-xs font-medium text-muted-foreground/70">{label}</div>
      <FormSearchSelect<TenantUser>
        placeholder="请选择协作人"
        searchPlaceholder="按姓名或账号搜索"
        options={collaboratorOptions}
        loading={searchLoading}
        disabled={disabled}
        emptyHint="请输入姓名或账号进行搜索"
        notFoundContent="暂无匹配成员"
        menuZIndex={200}
        onSearch={handleSearchCollaborators}
        onSelect={(option) => {
          if (option.data) void onAdd(option.data)
        }}
        renderOption={(option) => {
          const isAdding = addingMemberId === option.value
          return (
            <>
              <div className="min-w-0 flex-1">
                <div className="truncate font-medium text-foreground">{option.label}</div>
                {option.description ? (
                  <div className="truncate text-[10px] text-muted-foreground/60">{option.description}</div>
                ) : null}
              </div>
              {option.disabled && option.disabledHint ? (
                <span className="shrink-0 text-[10px] text-muted-foreground/50">{option.disabledHint}</span>
              ) : isAdding ? (
                <Loader2 size={13} className="shrink-0 animate-spin text-muted-foreground/60" />
              ) : (
                <UserPlus size={13} className="shrink-0 text-muted-foreground/60" />
              )}
            </>
          )
        }}
      />
    </div>
  )
}
