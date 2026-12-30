import { Ruler } from 'lucide-react'
import { useEffect, useState } from 'react'
import { getSizeRecommendation } from '../../services/sizeService'
import { detectClothType } from '../../utils/clothType'

const ALIASES = { '2XL': 'XXL', XXXL: '3XL' }

function normaliseSize(value) {
  const text = String(value).trim().toUpperCase()
  return ALIASES[text] || text
}

// Is the recommended size one the shop actually lists for this product?
function findListedSize(sizes, letter, inches) {
  if (!Array.isArray(sizes)) return { listed: false, match: null }
  const wanted = [letter, inches ? String(inches) : null].filter(Boolean)
  const match = sizes.find((size) => wanted.includes(normaliseSize(size))) || null
  return { listed: sizes.length > 0, match }
}

function SizeRow({ garment, clothType, data }) {
  const letter = data.sizes[clothType]
  const inches = clothType === 'lower' ? data.waist_inches : null
  const { listed, match } = findListedSize(garment.sizes, letter, inches)

  return (
    <li className="flex items-start gap-4 py-4">
      <span className="flex h-14 min-w-14 items-center justify-center rounded-md bg-ink px-3 text-lg font-semibold text-surface">
        {letter}
      </span>
      <div className="min-w-0 flex-1">
        <p className="truncate font-semibold text-ink">{garment.title || garment.name}</p>
        <p className="mt-1 text-sm text-muted">
          We recommend size <strong className="text-ink">{letter}</strong>
          {inches ? ` (waist ${inches})` : ''}
        </p>
        {listed ? (
          <p className={`mt-1 text-sm ${match ? 'text-success' : 'text-muted'}`}>
            {match ? `Listed for this product as ${match}` : 'This size is not listed for this product'}
          </p>
        ) : null}
        {garment.selectedSize && normaliseSize(garment.selectedSize) !== letter && garment.selectedSize !== match ? (
          <p className="mt-1 text-sm text-muted">You selected {garment.selectedSize}</p>
        ) : null}
      </div>
    </li>
  )
}

function SizeRecommendation({ photo, product, lowerProduct }) {
  const [state, setState] = useState({ status: 'loading' })
  const [attempt, setAttempt] = useState(0)
  const hasPhoto = Boolean(photo?.previewUrl)

  useEffect(() => {
    if (!photo?.previewUrl) return undefined
    let active = true
    getSizeRecommendation(photo)
      .then((data) => active && setState({ status: 'done', key: photo.previewUrl, data }))
      .catch((error) => active && setState({ status: 'error', key: photo.previewUrl, error }))
    return () => {
      active = false
    }
  }, [photo, attempt])

  if (!hasPhoto) return null

  const current = state.key === photo.previewUrl ? state : { status: 'loading' }
  // Without a chosen product (upload step), show the size for each kind of clothing
  const garments = product
    ? [
        { garment: product, clothType: lowerProduct ? 'upper' : detectClothType(product) },
        ...(lowerProduct ? [{ garment: lowerProduct, clothType: 'lower' }] : []),
      ]
    : [
        { garment: { title: 'Tops' }, clothType: 'upper' },
        { garment: { title: 'Bottoms' }, clothType: 'lower' },
        { garment: { title: 'Dresses and sets' }, clothType: 'overall' },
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
              <SizeRow key={clothType} garment={garment} clothType={clothType} data={current.data} />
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
          <p className="mt-4 text-xs leading-5 text-muted">
            An estimate from one photo, using a general size guide. Check the brand's size chart before buying.
          </p>
        </>
      ) : null}
    </section>
  )
}

export default SizeRecommendation
