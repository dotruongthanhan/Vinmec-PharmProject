import { AlertTriangle } from 'lucide-react'
import { useEffect, useRef, useState } from 'react'
import { cn } from '@/lib/cn'
import { dinhDangGiaTri, dinhDangNgayDayDu } from './dungMoHinh'
import type { ChuoiXetNghiem, DiemXetNghiem, MoHinhNhieuXetNghiem } from './nhieuXetNghiem'

export interface HinhNhieuXetNghiemProps {
  moHinh: MoHinhNhieuXetNghiem
  chieuRong?: number
  toanMan?: boolean
  className?: string
}

interface DiemDangXem {
  chuoi: ChuoiXetNghiem
  diem: DiemXetNghiem
}

const SVG_W = 320
const SVG_H = 130
const TRAI = 44
const PHAI = 304
const TREN = 18
const DUOI = 104
const PLOT_W = PHAI - TRAI
const PLOT_H = DUOI - TREN
const NET_DUT_CHUOI = '5 3'

function dinhDangSo(value: number): string {
  return dinhDangGiaTri(value, '0.00')
}

function dinhDangNgayNganVn(ms: number): string {
  const iso = new Date(ms).toISOString()
  return dinhDangNgayDayDu(iso).replace(/^(\d{2}\/\d{2})\/\d{4}\s+/, '$1 ')
}

function dinhDangKhoangThamChieu(
  nguongDuoi: number | null,
  nguongTren: number | null,
  donVi: string,
): string | null {
  const hauTo = donVi ? ` ${donVi}` : ''
  if (nguongDuoi !== null && nguongTren !== null) {
    return `${dinhDangSo(nguongDuoi)}–${dinhDangSo(nguongTren)}${hauTo}`
  }
  if (nguongDuoi !== null) {
    return `≥ ${dinhDangSo(nguongDuoi)}${hauTo}`
  }
  if (nguongTren !== null) {
    return `≤ ${dinhDangSo(nguongTren)}${hauTo}`
  }
  return null
}

function tinhMienY(chuoi: ChuoiXetNghiem): { yMin: number; yMax: number } {
  const vals = chuoi.diem.map((d) => d.giaTri)
  if (chuoi.nguongDuoi !== null) vals.push(chuoi.nguongDuoi)
  if (chuoi.nguongTren !== null) vals.push(chuoi.nguongTren)

  const rawMin = Math.min(...vals)
  const rawMax = Math.max(...vals)
  const span = rawMax - rawMin
  const pad = span > 1e-9 ? span * 0.16 : Math.abs(rawMin) > 0 ? Math.abs(rawMin) * 0.16 : 1
  return { yMin: rawMin - pad, yMax: rawMax + pad }
}

function taoVachY(yMin: number, yMax: number): number[] {
  const span = yMax - yMin
  if (!Number.isFinite(span) || span <= 1e-9) return [yMin]
  const rawStep = span / 3
  const mag = 10 ** Math.floor(Math.log10(rawStep))
  const norm = rawStep / mag
  const nice = norm <= 1 ? 1 : norm <= 2 ? 2 : norm <= 2.5 ? 2.5 : norm <= 5 ? 5 : 10
  const step = nice * mag
  const start = Math.ceil(yMin / step) * step
  const ticks: number[] = []
  for (let v = start; v <= yMax + step * 1e-6; v += step) {
    ticks.push(Number(v.toFixed(6)))
    if (ticks.length >= 4) break
  }
  if (ticks.length < 2) {
    return [Number(yMin.toFixed(2)), Number(yMax.toFixed(2))]
  }
  return ticks
}

function BieuDoNho({
  chuoi,
  mien,
  noiBat,
  biMo,
  daGhim,
  nhanDau,
  nhanCuoi,
  cardRef,
  onHoverChuoi,
  onLeaveChuoi,
  onToggleGhim,
  onChonDiem,
  onBoDiem,
}: {
  chuoi: ChuoiXetNghiem
  mien: { tu: number; den: number }
  noiBat: boolean
  biMo: boolean
  daGhim: boolean
  nhanDau: string
  nhanCuoi: string
  cardRef: (el: HTMLElement | null) => void
  onHoverChuoi: (khoa: string) => void
  onLeaveChuoi: (khoa: string) => void
  onToggleGhim: (khoa: string) => void
  onChonDiem: (info: DiemDangXem) => void
  onBoDiem: (khoa: string, thoiDiem: string) => void
}) {
  const tieuDeNho = chuoi.donVi ? `${chuoi.ten} (${chuoi.donVi})` : chuoi.ten
  const { yMin, yMax } = tinhMienY(chuoi)
  const vachY = taoVachY(yMin, yMax)
  const motDiem = chuoi.diem.length === 1
  const cungMocThoiGian = mien.den <= mien.tu

  const mapX = (ms: number): number => {
    if (cungMocThoiGian) return Number(((TRAI + PHAI) / 2).toFixed(2))
    return Number((TRAI + ((ms - mien.tu) / (mien.den - mien.tu)) * PLOT_W).toFixed(2))
  }

  const mapY = (val: number): number => {
    const span = Math.max(1e-9, yMax - yMin)
    return Number((DUOI - ((val - yMin) / span) * PLOT_H).toFixed(2))
  }

  const toaDoDiem = chuoi.diem.map((diem) => ({
    diem,
    cx: mapX(diem.thoiDiemMs),
    cy: mapY(diem.giaTri),
  }))

  const duongPoints = toaDoDiem.map((p) => `${p.cx},${p.cy}`).join(' ')
  const khoangText = dinhDangKhoangThamChieu(chuoi.nguongDuoi, chuoi.nguongTren, chuoi.donVi)

  return (
    <article
      ref={cardRef}
      aria-label={tieuDeNho}
      onMouseEnter={() => onHoverChuoi(chuoi.khoa)}
      onMouseLeave={() => onLeaveChuoi(chuoi.khoa)}
      onFocus={() => onHoverChuoi(chuoi.khoa)}
      onBlur={(e) => {
        if (!e.currentTarget.contains(e.relatedTarget as Node | null)) {
          onLeaveChuoi(chuoi.khoa)
        }
      }}
      onClick={() => onToggleGhim(chuoi.khoa)}
      className={cn(
        'flex min-w-0 cursor-pointer flex-col gap-1 rounded-sm border bg-surface p-2.5 motion-safe:transition-opacity motion-safe:duration-150 motion-reduce:transition-none',
        daGhim || noiBat ? 'border-primary-line ring-1 ring-primary-line/40' : 'border-line',
        biMo ? 'opacity-25' : 'opacity-100',
      )}
    >
      <div className="flex min-w-0 items-baseline justify-between gap-2">
        <h3 className="min-w-0 text-xs font-semibold text-fg break-words">{tieuDeNho}</h3>
        {motDiem ? (
          <span className="shrink-0 text-2xs text-fg-subtle">1 lần đo</span>
        ) : null}
      </div>

      <svg
        viewBox={`0 0 ${SVG_W} ${SVG_H}`}
        role="img"
        aria-label={tieuDeNho}
        className="block h-auto w-full"
      >
        <title>{tieuDeNho}</title>

        {/* Lưới ngang và vạch trục tung riêng */}
        {vachY.map((tick, idx) => {
          const y = mapY(tick)
          return (
            <g key={`y-${idx}`}>
              <line
                x1={TRAI}
                y1={y}
                x2={PHAI}
                y2={y}
                stroke="var(--color-line)"
                strokeWidth={1}
              />
              <text
                x={TRAI - 6}
                y={y + 3}
                textAnchor="end"
                fontSize="9.5"
                fill="var(--color-fg-subtle)"
                className="font-mono tabular-nums"
              >
                {dinhDangSo(tick)}
              </text>
            </g>
          )
        })}

        {/* Khoảng tham chiếu: dải nền khi đủ hai ngưỡng, đường ngang nét đứt khi chỉ có một bên */}
        {chuoi.nguongDuoi !== null && chuoi.nguongTren !== null ? (
          <g>
            {(() => {
              const yTren = mapY(chuoi.nguongTren)
              const yDuoi = mapY(chuoi.nguongDuoi)
              const yTop = Math.min(yTren, yDuoi)
              const h = Math.max(1, Math.abs(yDuoi - yTren))
              return (
                <>
                  <rect
                    x={TRAI}
                    y={yTop}
                    width={PLOT_W}
                    height={h}
                    fill="var(--color-success-solid)"
                    fillOpacity={0.12}
                  />
                  <line
                    x1={TRAI}
                    y1={yTop}
                    x2={PHAI}
                    y2={yTop}
                    stroke="var(--color-success-line)"
                    strokeOpacity={0.7}
                    strokeWidth={1}
                    strokeDasharray="3 3"
                  />
                  <line
                    x1={TRAI}
                    y1={yTop + h}
                    x2={PHAI}
                    y2={yTop + h}
                    stroke="var(--color-success-line)"
                    strokeOpacity={0.7}
                    strokeWidth={1}
                    strokeDasharray="3 3"
                  />
                </>
              )
            })()}
          </g>
        ) : chuoi.nguongDuoi !== null ? (
          <line
            x1={TRAI}
            y1={mapY(chuoi.nguongDuoi)}
            x2={PHAI}
            y2={mapY(chuoi.nguongDuoi)}
            stroke="var(--color-fg-subtle)"
            strokeWidth={1.25}
            strokeDasharray="4 3"
          />
        ) : chuoi.nguongTren !== null ? (
          <line
            x1={TRAI}
            y1={mapY(chuoi.nguongTren)}
            x2={PHAI}
            y2={mapY(chuoi.nguongTren)}
            stroke="var(--color-fg-subtle)"
            strokeWidth={1.25}
            strokeDasharray="4 3"
          />
        ) : null}

        {/* Đường trục thời gian */}
        <line
          x1={TRAI}
          y1={DUOI}
          x2={PHAI}
          y2={DUOI}
          stroke="var(--color-line-strong)"
          strokeWidth={1}
        />

        {/* Nhãn trục thời gian (đầu và cuối dd/MM HH:mm giờ Việt Nam) */}
        {cungMocThoiGian ? (
          <text
            x={(TRAI + PHAI) / 2}
            y={DUOI + 15}
            textAnchor="middle"
            fontSize="9.5"
            fill="var(--color-fg-subtle)"
            className="font-mono tabular-nums"
          >
            {nhanDau}
          </text>
        ) : (
          <>
            <text
              x={TRAI}
              y={DUOI + 15}
              textAnchor="start"
              fontSize="9.5"
              fill="var(--color-fg-subtle)"
              className="font-mono tabular-nums"
            >
              {nhanDau}
            </text>
            <text
              x={PHAI}
              y={DUOI + 15}
              textAnchor="end"
              fontSize="9.5"
              fill="var(--color-fg-subtle)"
              className="font-mono tabular-nums"
            >
              {nhanCuoi}
            </text>
          </>
        )}

        {/* Đường nối khi có từ 2 điểm trở lên */}
        {!motDiem ? (
          <polyline
            fill="none"
            stroke={chuoi.mau}
            strokeWidth={2}
            strokeDasharray={chuoi.netDut ? NET_DUT_CHUOI : undefined}
            strokeLinejoin="round"
            strokeLinecap="round"
            points={duongPoints}
          />
        ) : null}

        {/* Các điểm đo */}
        {toaDoDiem.map(({ diem, cx, cy }, idx) => {
          const laDauHoacCuoi = idx === 0 || idx === toaDoDiem.length - 1
          const laNgoaiNguong = diem.ngoaiNguong === true
          const giaTriChu = dinhDangSo(diem.giaTri)
          const moTaDiem = `${chuoi.ten}: ${giaTriChu}${chuoi.donVi ? ` ${chuoi.donVi}` : ''} lúc ${dinhDangNgayDayDu(diem.thoiDiem)}${khoangText ? `, tham chiếu ${khoangText}` : ''}${laNgoaiNguong ? ' (ngoài ngưỡng)' : ''}`

          const labelAnchor =
            cx < TRAI + 28 ? 'start' : cx > PHAI - 28 ? 'end' : 'middle'
          const labelY = cy - 10 < TREN + 4 ? cy + 16 : cy - 9

          return (
            <g
              key={`${chuoi.khoa}-${idx}`}
              tabIndex={0}
              role="img"
              aria-label={moTaDiem}
              className="cursor-pointer outline-none"
              onMouseEnter={() => onChonDiem({ chuoi, diem })}
              onMouseLeave={() => onBoDiem(chuoi.khoa, diem.thoiDiem)}
              onFocus={() => onChonDiem({ chuoi, diem })}
              onBlur={() => onBoDiem(chuoi.khoa, diem.thoiDiem)}
              onClick={(e) => {
                e.stopPropagation()
                onChonDiem({ chuoi, diem })
              }}
            >
              <title>{moTaDiem}</title>
              <circle cx={cx} cy={cy} r={10} fill="transparent" />
              {laNgoaiNguong ? (
                <circle
                  cx={cx}
                  cy={cy}
                  r={7}
                  fill="none"
                  stroke="var(--color-danger-solid)"
                  strokeWidth={1.75}
                />
              ) : null}
              <circle
                cx={cx}
                cy={cy}
                r={4}
                fill={chuoi.mau}
                stroke="var(--color-surface)"
                strokeWidth={1.5}
              />
              {laDauHoacCuoi ? (
                <text
                  x={cx}
                  y={labelY}
                  textAnchor={labelAnchor}
                  fontSize="10"
                  fontWeight="600"
                  fill="var(--color-fg)"
                  className="font-mono tabular-nums"
                  pointerEvents="none"
                >
                  {giaTriChu}
                </text>
              ) : null}
            </g>
          )
        })}
      </svg>
    </article>
  )
}

/**
 * Hiển thị nhiều chỉ số xét nghiệm dưới dạng lưới biểu đồ nhỏ riêng biệt:
 * mỗi chỉ số có trục tung riêng kèm đơn vị, cùng miền thời gian và chú giải tương tác.
 */
export function HinhNhieuXetNghiem({
  moHinh,
  chieuRong,
  toanMan = false,
  className = '',
}: HinhNhieuXetNghiemProps) {
  const hostRef = useRef<HTMLDivElement | null>(null)
  const cardRefs = useRef<Map<string, HTMLElement>>(new Map())
  const [chieuRongDo, setChieuRongDo] = useState<number>(chieuRong ?? (toanMan ? 960 : 640))
  const [ghimKhoa, setGhimKhoa] = useState<string | null>(null)
  const [noiKhoa, setNoiKhoa] = useState<string | null>(null)
  const [diemDangXem, setDiemDangXem] = useState<DiemDangXem | null>(null)

  useEffect(() => {
    if (chieuRong !== undefined) {
      setChieuRongDo(chieuRong)
    }
  }, [chieuRong])

  useEffect(() => {
    const el = hostRef.current
    if (!el || typeof ResizeObserver === 'undefined') return
    const observer = new ResizeObserver(([entry]) => {
      if (entry.contentRect.width > 0) {
        setChieuRongDo(Math.floor(entry.contentRect.width))
      }
    })
    observer.observe(el)
    return () => observer.disconnect()
  }, [])

  const laRong = chieuRongDo >= 720
  const khoaHoatDong = noiKhoa ?? ghimKhoa
  const nhanDau = dinhDangNgayNganVn(moHinh.mien.tu)
  const nhanCuoi = dinhDangNgayNganVn(moHinh.mien.den)

  const handleToggleGhim = (khoa: string) => {
    const next = ghimKhoa === khoa ? null : khoa
    setGhimKhoa(next)
    if (next) {
      const card = cardRefs.current.get(next)
      if (card && typeof card.scrollIntoView === 'function') {
        const giamChuyenDong =
          typeof window !== 'undefined' &&
          typeof window.matchMedia === 'function' &&
          window.matchMedia('(prefers-reduced-motion: reduce)').matches
        card.scrollIntoView({
          block: 'nearest',
          behavior: giamChuyenDong ? 'auto' : 'smooth',
        })
      }
    }
  }

  const handleLeaveChuoi = (khoa: string) => {
    setNoiKhoa((prev) => (prev === khoa ? null : prev))
  }

  const handleBoDiem = (khoa: string, thoiDiem: string) => {
    setDiemDangXem((prev) =>
      prev && prev.chuoi.khoa === khoa && prev.diem.thoiDiem === thoiDiem ? null : prev,
    )
  }

  const khoangDiemDangXem = diemDangXem
    ? dinhDangKhoangThamChieu(
        diemDangXem.chuoi.nguongDuoi,
        diemDangXem.chuoi.nguongTren,
        diemDangXem.chuoi.donVi,
      )
    : null

  return (
    <div ref={hostRef} className={cn('flex min-w-0 w-full flex-col gap-3', className)}>
      <div
        className={cn(
          'flex min-w-0 w-full',
          laRong ? 'flex-row items-start gap-4' : 'flex-col gap-3',
        )}
      >
        {/* Chú giải: bên PHẢI khi >= 720px, nằm TRÊN khi hẹp */}
        <div
          aria-label="Chú giải chỉ số xét nghiệm"
          className={cn(
            'flex min-w-0',
            laRong
              ? 'order-2 w-64 shrink-0 flex-col gap-1.5'
              : 'order-1 w-full flex-wrap gap-1.5',
          )}
        >
          {moHinh.chuoi.map((chuoi) => {
            const dau = chuoi.diem[0]
            const cuoi = chuoi.diem[chuoi.diem.length - 1]
            const daGhim = ghimKhoa === chuoi.khoa
            const noiBat = khoaHoatDong === chuoi.khoa
            const biMo = khoaHoatDong !== null && khoaHoatDong !== chuoi.khoa
            const lanCuoiNgoaiNguong = cuoi?.ngoaiNguong === true
            const khoangText = dinhDangKhoangThamChieu(
              chuoi.nguongDuoi,
              chuoi.nguongTren,
              chuoi.donVi,
            )

            return (
              <button
                key={chuoi.khoa}
                type="button"
                aria-pressed={daGhim}
                onMouseEnter={() => setNoiKhoa(chuoi.khoa)}
                onMouseLeave={() => handleLeaveChuoi(chuoi.khoa)}
                onFocus={() => setNoiKhoa(chuoi.khoa)}
                onBlur={() => handleLeaveChuoi(chuoi.khoa)}
                onClick={() => handleToggleGhim(chuoi.khoa)}
                className={cn(
                  'min-w-0 cursor-pointer rounded-sm border bg-surface text-left text-xs text-fg motion-safe:transition-opacity motion-safe:duration-150 motion-reduce:transition-none',
                  laRong ? 'flex w-full flex-col gap-0.5 px-2.5 py-2' : 'inline-flex max-w-full flex-wrap items-center gap-1.5 px-2 py-1',
                  daGhim || noiBat
                    ? 'border-primary-line bg-primary-soft/40'
                    : 'border-line hover:bg-surface-hover',
                  biMo ? 'opacity-25' : 'opacity-100',
                )}
              >
                <span className="flex min-w-0 items-center gap-1.5">
                  <svg
                    width="18"
                    height="10"
                    viewBox="0 0 18 10"
                    aria-hidden="true"
                    className="shrink-0"
                  >
                    <line
                      x1="1"
                      y1="5"
                      x2="17"
                      y2="5"
                      stroke={chuoi.mau}
                      strokeWidth="2"
                      strokeDasharray={chuoi.netDut ? '4 2' : undefined}
                    />
                    <circle cx="9" cy="5" r="2.75" fill={chuoi.mau} />
                  </svg>
                  <span className="min-w-0 font-medium text-fg break-words">{chuoi.ten}</span>
                  {chuoi.donVi ? (
                    <span className="shrink-0 text-2xs text-fg-muted">({chuoi.donVi})</span>
                  ) : null}
                </span>

                {laRong ? (
                  <>
                    <span className="pl-6 font-mono text-2xs text-fg-muted tabular-nums">
                      {chuoi.diem.length >= 2
                        ? `${dinhDangSo(dau.giaTri)} → ${dinhDangSo(cuoi.giaTri)}`
                        : `${dinhDangSo(dau.giaTri)} (1 lần đo)`}
                    </span>
                    {khoangText ? (
                      <span className="pl-6 text-2xs text-fg-subtle tabular-nums">
                        Tham chiếu: {khoangText}
                      </span>
                    ) : null}
                    {lanCuoiNgoaiNguong ? (
                      <span className="inline-flex items-center gap-1 pl-6 text-2xs font-medium text-fg">
                        <AlertTriangle
                          className="size-3 shrink-0 text-danger-fg"
                          strokeWidth={1.75}
                          aria-hidden="true"
                        />
                        <span>ngoài ngưỡng</span>
                      </span>
                    ) : null}
                  </>
                ) : lanCuoiNgoaiNguong ? (
                  <span className="inline-flex items-center gap-1 text-2xs font-medium text-fg">
                    <AlertTriangle
                      className="size-3 shrink-0 text-danger-fg"
                      strokeWidth={1.75}
                      aria-hidden="true"
                    />
                    <span>ngoài ngưỡng</span>
                  </span>
                ) : null}
              </button>
            )
          })}
        </div>

        {/* Lưới biểu đồ nhỏ */}
        <div
          className={cn(
            'grid min-w-0 gap-2.5',
            laRong ? 'order-1 flex-1' : 'order-2 w-full',
            !toanMan && !laRong && 'grid-cols-1',
          )}
          style={
            toanMan || laRong
              ? { gridTemplateColumns: `repeat(auto-fit, minmax(min(${toanMan ? 340 : 260}px, 100%), 1fr))` }
              : undefined
          }
        >
          {moHinh.chuoi.map((chuoi) => (
            <BieuDoNho
              key={chuoi.khoa}
              chuoi={chuoi}
              mien={moHinh.mien}
              noiBat={khoaHoatDong === chuoi.khoa}
              biMo={khoaHoatDong !== null && khoaHoatDong !== chuoi.khoa}
              daGhim={ghimKhoa === chuoi.khoa}
              nhanDau={nhanDau}
              nhanCuoi={nhanCuoi}
              cardRef={(el) => {
                if (el) cardRefs.current.set(chuoi.khoa, el)
                else cardRefs.current.delete(chuoi.khoa)
              }}
              onHoverChuoi={setNoiKhoa}
              onLeaveChuoi={handleLeaveChuoi}
              onToggleGhim={handleToggleGhim}
              onChonDiem={setDiemDangXem}
              onBoDiem={handleBoDiem}
            />
          ))}
        </div>
      </div>

      {/* Dòng thông tin cố định dưới lưới (không làm nhảy bố cục) */}
      <div
        role="status"
        aria-live="polite"
        className="flex min-h-9 min-w-0 flex-wrap items-center justify-between gap-x-3 gap-y-1 rounded-sm border border-line bg-surface-muted/60 px-3 py-1.5 text-xs text-fg-muted"
      >
        {diemDangXem ? (
          <>
            <span className="min-w-0 font-medium text-fg tabular-nums break-words">
              {diemDangXem.chuoi.ten}:{' '}
              <span className="font-mono font-semibold">
                {dinhDangSo(diemDangXem.diem.giaTri)}
                {diemDangXem.chuoi.donVi ? ` ${diemDangXem.chuoi.donVi}` : ''}
              </span>{' '}
              · {dinhDangNgayDayDu(diemDangXem.diem.thoiDiem)}
              {diemDangXem.diem.ngoaiNguong === true ? ' · ngoài ngưỡng' : ''}
            </span>
            <span className="font-mono text-2xs text-fg-subtle tabular-nums">
              {khoangDiemDangXem ? `Tham chiếu: ${khoangDiemDangXem}` : 'Không có khoảng tham chiếu'}
            </span>
          </>
        ) : (
          <span className="text-fg-subtle">
            Di chuột hoặc nhấn Tab vào điểm đo để xem thời điểm, giá trị và khoảng tham chiếu.
          </span>
        )}
      </div>
    </div>
  )
}
