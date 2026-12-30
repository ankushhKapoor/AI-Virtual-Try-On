import { request } from './api'

// One request per photo: revisiting a result must not run the model again
const cache = new Map()
// Height and weight typed for a photo, so the result page reuses them
const bodyDetails = new Map()

function getSizeRecommendation(photo, { height, weight } = {}) {
  const key = `${photo.previewUrl}|${height || ''}|${weight || ''}`
  if (!cache.has(key)) {
    const pending = (async () => {
      const image = photo.file instanceof Blob
        ? photo.file
        : await fetch(photo.previewUrl).then((response) => response.blob())
      const body = new FormData()
      body.append('person_image', image, photo.fileName || 'person.jpg')
      if (height) body.append('height_cm', height)
      if (weight) body.append('weight_kg', weight)
      return request('/size/recommend', { method: 'POST', body })
    })()
    // Forget failures so that "Try again" really tries again
    pending.catch(() => cache.delete(key))
    cache.set(key, pending)
  }
  return cache.get(key)
}

export { getSizeRecommendation, bodyDetails }
