import { useState, type DragEvent } from 'react'
import type { DiscountType } from '../../../api/quotes'
import { btnPrimary, inputClass, selectClass } from '../../../components/ui/classes'
import { ProductDescription } from '../../../components/ui/ProductDescription'
import { openOnKey } from '../../../components/ui/openOnKey'
import { formatMoney, formatPrice } from '../../../shared/format'
import {
  checkQuoteLine,
  formatCents,
  type QuoteLineItem,
} from './quoteLineItem'
import type { QuoteFigures } from './quoteTotals'

const price = (cents: bigint) => formatPrice(formatCents(cents))

function Warning({ children }: { children: string }) {
  return (
    <span role="status" className="font-medium text-quotex-error">
      <span aria-hidden>⚠ </span>
      {children}
    </span>
  )
}

type Props = {
  items: QuoteLineItem[]
  figures: QuoteFigures
  discountType: Exclude<DiscountType, ''>
  discountValue: string
  onDiscountChange: (type: Exclude<DiscountType, ''>, value: string) => void
  onUpdate: (key: string, patch: Partial<QuoteLineItem>) => void
  onSelectProduct: (key: string) => void
  onRequestRemove: (key: string) => void
  onReorder: (fromIndex: number, toIndex: number) => void
  onAdd: () => void
}

export function QuoteItemsEditor({
  items,
  figures,
  discountType,
  discountValue,
  onDiscountChange,
  onUpdate,
  onSelectProduct,
  onRequestRemove,
  onReorder,
  onAdd,
}: Props) {
  const [dragIndex, setDragIndex] = useState<number | null>(null)
  const [overIndex, setOverIndex] = useState<number | null>(null)

  function onDragStart(e: DragEvent, index: number) {
    setDragIndex(index)
    e.dataTransfer.effectAllowed = 'move'
    e.dataTransfer.setData('text/plain', String(index))
  }

  function onDragOver(e: DragEvent, index: number) {
    e.preventDefault()
    e.dataTransfer.dropEffect = 'move'
    if (overIndex !== index) setOverIndex(index)
  }

  function onDrop(e: DragEvent, toIndex: number) {
    e.preventDefault()
    const from = dragIndex ?? Number(e.dataTransfer.getData('text/plain'))
    if (Number.isFinite(from) && from !== toIndex) onReorder(from, toIndex)
    setDragIndex(null)
    setOverIndex(null)
  }

  function onDragEnd() {
    setDragIndex(null)
    setOverIndex(null)
  }

  return (
    <div className="bg-quotex-bg/30 border border-quotex-border rounded-lg p-4 sm:p-6 min-w-0">
      <h3 className="text-lg font-semibold text-quotex-text mb-4">Quote Items</h3>
      <div className="space-y-4">
        {items.map((it, index) => {
          const check = checkQuoteLine(it)
          const showInlineErrors =
            !check.isBlank &&
            check.errors.filter((msg) => msg !== 'Please select a product.' && msg !== 'Please enter a unit price.')
          const inlineErrors = showInlineErrors ? showInlineErrors : []
          const productId = `quote-item-${it.key}-product`
          const priceId = `quote-item-${it.key}-price`
          const qtyId = `quote-item-${it.key}-quantity`
          const isDragging = dragIndex === index
          const isOver = overIndex === index && dragIndex !== null && dragIndex !== index
          const profit = figures.lines[index]
          return (
            <div
              key={it.key}
              onDragOver={(e) => onDragOver(e, index)}
              onDrop={(e) => onDrop(e, index)}
              className={`quote-item bg-quotex-surface border rounded-lg p-4 sm:p-5 min-w-0 transition-opacity ${
                isDragging
                  ? 'opacity-40 border-primary'
                  : isOver
                    ? 'border-primary border-dashed'
                    : inlineErrors.length > 0
                      ? 'border-quotex-error/60'
                      : 'border-quotex-border'
              }`}
            >
              <div className="grid grid-cols-1 md:grid-cols-12 gap-4 min-w-0">
                <div className="md:col-span-1 flex items-center justify-center">
                  <button
                    type="button"
                    draggable
                    onDragStart={(e) => onDragStart(e, index)}
                    onDragEnd={onDragEnd}
                    className="p-2 text-quotex-text-muted hover:text-quotex-text cursor-grab active:cursor-grabbing touch-none"
                    title="Drag to reorder"
                    aria-label="Drag to reorder"
                  >
                    <svg className="w-5 h-5" fill="currentColor" viewBox="0 0 20 20" aria-hidden>
                      <path d="M7 4a1.5 1.5 0 11-3 0 1.5 1.5 0 013 0zm0 6a1.5 1.5 0 11-3 0 1.5 1.5 0 013 0zm0 6a1.5 1.5 0 11-3 0 1.5 1.5 0 013 0zm9-12a1.5 1.5 0 11-3 0 1.5 1.5 0 013 0zm0 6a1.5 1.5 0 11-3 0 1.5 1.5 0 013 0zm0 6a1.5 1.5 0 11-3 0 1.5 1.5 0 013 0z" />
                    </svg>
                  </button>
                </div>
                <div className="md:col-span-3 min-w-0">
                  <label className="label" htmlFor={productId}>
                    <span className="label-text font-medium text-quotex-text">
                      Product <span className="text-error">*</span>
                    </span>
                  </label>
                  <input
                    id={productId}
                    type="text"
                    readOnly
                    value={it.productName}
                    placeholder="Select a product"
                    onClick={() => onSelectProduct(it.key)}
                    onKeyDown={openOnKey(() => onSelectProduct(it.key))}
                    aria-haspopup="dialog"
                    className={`${inputClass} cursor-pointer`}
                  />
                  {it.modelNumber && (
                    <div className="text-xs text-quotex-text-muted mt-1 truncate">
                      Model: {it.modelNumber}
                    </div>
                  )}
                </div>
                <div className="md:col-span-2 min-w-0">
                  <label className="label" htmlFor={priceId}>
                    <span className="label-text font-medium text-quotex-text">
                      Sales Price <span className="text-error">*</span>
                    </span>
                  </label>
                  <input
                    id={priceId}
                    type="text"
                    inputMode="decimal"
                    value={it.unitPrice}
                    onChange={(e) => onUpdate(it.key, { unitPrice: e.target.value })}
                    className={inputClass}
                  />
                </div>
                <div className="md:col-span-2 min-w-0">
                  <label className="label" htmlFor={`quote-item-${it.key}-cost`}>
                    <span className="label-text font-medium text-quotex-text">Cost Price</span>
                  </label>
                  <input
                    id={`quote-item-${it.key}-cost`}
                    type="text"
                    inputMode="decimal"
                    value={it.costPrice}
                    onChange={(e) => onUpdate(it.key, { costPrice: e.target.value })}
                    className={inputClass}
                  />
                </div>
                <div className="md:col-span-1 min-w-0">
                  <label className="label" htmlFor={qtyId}>
                    <span className="label-text font-medium text-quotex-text">
                      Qty <span className="text-error">*</span>
                    </span>
                  </label>
                  <input
                    id={qtyId}
                    type="text"
                    inputMode="numeric"
                    value={it.quantity}
                    onChange={(e) => onUpdate(it.key, { quantity: e.target.value })}
                    className={inputClass}
                  />
                </div>
                <div className="md:col-span-2 min-w-0">
                  <label className="label">
                    <span className="label-text font-medium text-quotex-text">Line Total</span>
                  </label>
                  <div className="py-2.5 px-4 bg-primary/10 rounded-lg border border-primary/20 text-right font-semibold text-primary break-all">
                    {check.lineCents !== null ? formatPrice(formatCents(check.lineCents)) : '—'}
                  </div>
                </div>
                <div className="md:col-span-1 flex items-end justify-center">
                  {items.length > 1 && (
                    <button
                      type="button"
                      onClick={() => onRequestRemove(it.key)}
                      className="p-2 text-quotex-text-muted hover:text-quotex-error"
                      title="Remove item"
                      aria-label="Remove item"
                    >
                      ✕
                    </button>
                  )}
                </div>
              </div>
              <ProductDescription
                key={it.productId}
                name={it.productName}
                description={it.description}
                className="mt-3"
              />
              {profit ? (
                <p className="mt-3 flex flex-wrap items-baseline gap-x-3 gap-y-1 text-sm text-quotex-text-muted">
                  <span>
                    Profit{' '}
                    <span
                      className={profit.profitCents < 0n ? 'text-quotex-error' : 'text-quotex-text'}
                    >
                      {price(profit.profitCents)} ({formatMoney(profit.margin)}%)
                    </span>
                  </span>
                  {profit.warning ? <Warning>{profit.warning}</Warning> : null}
                </p>
              ) : null}
              {inlineErrors.length > 0 ? (
                <div role="alert" className="mt-3 text-xs text-quotex-error space-y-0.5">
                  {inlineErrors.map((msg) => (
                    <p key={msg}>{msg}</p>
                  ))}
                </div>
              ) : null}
            </div>
          )
        })}
      </div>

      <div className="mt-6 flex flex-col gap-4 sm:flex-row sm:items-start sm:justify-between">
        <button type="button" onClick={onAdd} className={btnPrimary}>
          Add Another Product
        </button>
        <dl className="w-full space-y-3 rounded-lg border border-quotex-border bg-quotex-bg/50 p-4 text-quotex-text sm:max-w-md">
          <div className="flex items-baseline justify-between gap-3">
            <dt className="font-medium">Subtotal</dt>
            <dd className="font-bold">{price(figures.subtotalCents)}</dd>
          </div>
          <div className="flex flex-wrap items-center justify-between gap-2">
            <dt className="font-medium">
              <label htmlFor="quote-discount">Discount</label>
            </dt>
            <dd className="flex items-center gap-2">
              <input
                id="quote-discount"
                type="text"
                inputMode="decimal"
                value={discountValue}
                placeholder="0"
                aria-invalid={figures.discountError !== null}
                onChange={(e) => onDiscountChange(discountType, e.target.value)}
                className={`${inputClass} !w-28 text-right`}
              />
              <select
                aria-label="Discount type"
                value={discountType}
                onChange={(e) =>
                  onDiscountChange(e.target.value as Exclude<DiscountType, ''>, discountValue)
                }
                className={`${selectClass} !w-24`}
              >
                <option value="percent">%</option>
                <option value="amount">SAR</option>
              </select>
            </dd>
          </div>
          {figures.discountError ? (
            <p role="alert" className="text-sm text-quotex-error">
              {figures.discountError}
            </p>
          ) : null}
          {figures.discountCents > 0n ? (
            <div className="flex items-baseline justify-between gap-3 text-quotex-text-muted">
              <dt>Discount taken off</dt>
              <dd>{price(-figures.discountCents)}</dd>
            </div>
          ) : null}
          <div className="flex items-baseline justify-between gap-3">
            <dt className="font-medium">Tax Amount</dt>
            <dd className="font-bold">{price(figures.taxCents)}</dd>
          </div>
          <div className="flex items-baseline justify-between gap-3 border-t border-quotex-border pt-3">
            <dt className="font-semibold">Grand Total</dt>
            <dd className="text-lg font-bold text-primary">{price(figures.totalCents)}</dd>
          </div>
          <div className="flex items-baseline justify-between gap-3 border-t border-quotex-border pt-3 text-sm">
            <dt className="text-quotex-text-muted">Profit (not printed)</dt>
            <dd
              className={`font-medium ${figures.profitCents < 0n ? 'text-quotex-error' : 'text-quotex-success'}`}
            >
              {price(figures.profitCents)} ({formatMoney(figures.margin)}%)
            </dd>
          </div>
          {figures.profitCents < 0n ? (
            <p className="text-sm">
              <Warning>This quote makes a loss.</Warning>
            </p>
          ) : null}
        </dl>
      </div>
    </div>
  )
}
