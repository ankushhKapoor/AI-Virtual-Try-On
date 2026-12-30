import { Ruler } from 'lucide-react'
import { useEffect, useState } from 'react'
import { bodyDetails, getSizeRecommendation } from '../../services/sizeService'
import { detectClothType } from '../../utils/clothType'

const ALIASES = { '2XL': 'XXL', XXXL: '3XL' }

function normaliseSize(value) {
  const text = String(value).trim().toUpperCase()
  return ALIASES[text] || text
}

// Is the recommended size one the shop actually lists for this product?
function findListedSize(sizes, size) {
  if (!Array.isArray(sizes)) return { listed: false, match: null }
  const wanted = [size.letter, String(size.ind)].filter(Boolean)
  const match = sizes.find((value) => wanted.includes(normaliseSize(value))) || null
  return { listed: sizes.length > 0, match }
}

function SizeRow({ garment, size }) {
  const { listed, match } = findListedSize(garment.sizes, size)
  const label = size.letter || size.ind
  const selected = garment.selectedSize && normaliseSize(garment.selectedSize)

  return (
    <li className="flex items-start gap-4 py-4">
      <span className="flex h-14 min-w-14 items-center justify-center rounded-md bg-ink px-3 text-lg font-semibold text-surface">
        {label}
      </span>
      <div className="min-w-0 flex-1">
        <p className="truncate font-semibold text-ink">{garment.title || garment.name}</p>
        <p className="mt-1 text-sm text-muted">
          We recommend <strong className="text-ink">IND {size.ind}</strong>
          {size.letter ? ` (${size.letter})` : ''}
        </p>
        {listed ? (
          <p className={`mt-1 text-sm ${match ? 'text-success' : 'text-muted'}`}>
            {match ? `Listed for this product as ${match}` : 'This size is not listed for this product'}
          </p>
        ) : null}
        {selected && selected !== size.letter && selected !== String(size.ind) ? (
          <p className="mt-1 text-sm text-muted">You selected {garment.selectedSize}</p>
        ) : null}
      </div>
    </li>
  )
}

const FIELDS = [
  { name: 'height', label: 'Height (cm)', min: 100, max: 230 },
  { name: 'weight', label: 'Weight (kg)', min: 25, max: 200 },
]

function BodyForm({ details, onSubmit }) {
  return (
    <form
      className="mt-4 border-t border-line pt-4 text-sm"
      onSubmit={(event) => {
        event.preventDefault()
        onSubmit(Object.fromEntries(new FormData(event.currentTarget)))
      }}
    >
      <p className="font-semibold text-ink">For a closer size (optional)</p>
      <p className="mt-1 text-muted">A photo cannot show your height or weight. Weight is used together with height.</p>
      <div className="mt-2 flex flex-wrap items-end gap-2">
        {FIELDS.map((field) => (
          <label key={field.name} className="text-muted">
            {field.label}
            <input
              id={`size-${field.name}`}
              name={field.name}
              type="number"
              min={field.min}
              max={field.max}
              step="any"
              defaultValue={details[field.name]}
              required={field.name === 'height' && Boolean(details.weight)}
              className="mt-1 block w-28 rounded-md border border-line bg-surface px-3 py-2 text-ink"
            />
          </label>
        ))}
        <button type="submit" className="rounded-md bg-ink px-4 py-2 font-semibold text-surface">
          Update size
        </button>
      </div>
    </form>
  )
}

function SizeRecommendation({ photo, product, lowerProduct }) {
  const [state, setState] = useState({ status: 'loading' })
  const [attempt, setAttempt] = useState(0)
  const [typed, setTyped] = useState({})
  const previewUrl = photo?.previewUrl
  const details = (previewUrl && typed.url === previewUrl ? typed.value : bodyDetails.get(previewUrl)) || {}
  const { height = '', weight = '' } = details
  const key = `${previewUrl}|${height}|${weight}`
  const hasPhoto = Boolean(photo?.previewUrl)

  useEffect(() => {
    if (!photo?.previewUrl) return undefined
    let active = true
    const requested = `${photo.previewUrl}|${height}|${weight}`
    getSizeRecommendation(photo, { height, weight })
      .then((data) => active && setState({ status: 'done', key: requested, data }))
      .catch((error) => active && setState({ status: 'error', key: requested, error }))
    return () => {
      active = false
    }
  }, [photo, height, weight, attempt])

  if (!hasPhoto) return null

  const current = state.key === key ? state : { status: 'loading' }
  // Without a chosen product (upload step), show the size for each kind of clothing
  const garments = product
    ? [
        { garment: product, clothType: lowerProduct ? 'upper' : detectClothType(product) },
        ...(lowerProduct ? [{ garment: lowerProduct, clothType: 'lower' }] : []),
      ]
    : [
        { garment: { title: 'Tops' }, clothType: 'upper' },
        { garment: { title: 'Bottoms' }, clothType: 'lower' },
        { garment: { title: 'Full outfits' }, clothType: 'overall' },
      ]

  return (
    <section aria-live="polite" className="mt-6 rounded-md border border-line bg-surface p-5 sm:p-7">
      <p className="inline-flex items-center gap-2 text-xs font-bold uppercase tracking-[0.14em] text-accent">
        <Ruler size={15} aria-hidden="true" /> Recommended Size
      </p>

      {current.status === 'loading' ? (
        <p className="mt-3 text-sm text-muted">Finding your size from your photo. The first time can take a few minutes.</p>
      ) : null}

      {current.status === 'error' ? (
        <div className="mt-3">
          <p className="text-sm text-muted">{current.error.message}</p>
          <button
            type="button"
            className="mt-2 text-sm font-semibold text-accent underline"
            onClick={() => {
              setState({ status: 'loading' })
              setAttempt((value) => value + 1)
            }}
          >
            Try again
          </button>
        </div>
      ) : null}

      {current.status === 'done' ? (
        <>
          <ul className="mt-2 divide-y divide-line">
            {garments.map(({ garment, clothType }) => (
              <SizeRow key={clothType} garment={garment} size={current.data.sizes[clothType]} />
            ))}
          </ul>
          <details className="mt-2 border-t border-line pt-4 text-sm">
            <summary className="cursor-pointer font-semibold text-ink">Estimated measurements</summary>
            <dl className="mt-3 grid grid-cols-3 gap-3">
              {['chest', 'waist', 'hip'].map((part) => (
                <div key={part}>
                  <dt className="capitalize text-muted">{part}</dt>
                  <dd className="font-semibold text-ink">{current.data.measurements[`${part}_cm`]} cm</dd>
                </div>
              ))}
            </dl>
          </details>
          <BodyForm
            key={previewUrl}
            details={details}
            onSubmit={(value) => {
              // Weight alone cannot be used, so ask for both
              if (value.weight && !value.height) {
                document.getElementById('size-height')?.focus()
                return
              }
              bodyDetails.set(previewUrl, value)
              setTyped({ url: previewUrl, value })
            }}
          />
          <p className="mt-4 text-xs leading-5 text-muted">
            An estimate from one photo, using a general India size guide. Check the brand's size chart before buying.
          </p>
        </>
      ) : null}
    </section>
  )
}

export default SizeRecommendation
