import { request } from './api'

// One request per photo: revisiting a result must not run the model again
const cache = new Map()

function getSizeRecommendation(photo) {
  const key = photo.previewUrl
  if (!cache.has(key)) {
    const pending = (async () => {
      const image = photo.file instanceof Blob
        ? photo.file
        : await fetch(photo.previewUrl).then((response) => response.blob())
      const body = new FormData()
      body.append('person_image', image, photo.fileName || 'person.jpg')
      return request('/size/recommend', { method: 'POST', body })
    })()
    // Forget failures so that "Try again" really tries again
    pending.catch(() => cache.delete(key))
    cache.set(key, pending)
  }
  return cache.get(key)
}

export { getSizeRecommendation }
