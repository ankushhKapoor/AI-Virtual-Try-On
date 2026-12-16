import { ImagePlus, RefreshCw, Upload, X } from 'lucide-react'
import { Camera } from 'lucide-react'
import { useEffect, useRef, useState } from 'react'
import Button from './Button'

const acceptedTypes = ['image/jpeg', 'image/png', 'image/webp']

function ImageUploader({ onImageSelect, onRemove, initialPreview = '', maxSizeMB = 10, className = '' }) {
  const inputRef = useRef(null)
  const videoRef = useRef(null)
  const streamRef = useRef(null)
  const [file, setFile] = useState(null)
  const [preview, setPreview] = useState(initialPreview)
  const [error, setError] = useState('')
  const [isDragging, setIsDragging] = useState(false)
  const [isCameraOpen, setIsCameraOpen] = useState(false)

  function stopCamera() {
    streamRef.current?.getTracks().forEach((track) => track.stop())
    streamRef.current = null
    if (videoRef.current) videoRef.current.srcObject = null
  }

  useEffect(() => {
    if (!file) {
      setPreview(initialPreview)
      return undefined
    }
    const objectUrl = URL.createObjectURL(file)
    setPreview(objectUrl)
    return () => URL.revokeObjectURL(objectUrl)
  }, [file, initialPreview])

  useEffect(() => () => stopCamera(), [])

  useEffect(() => {
    if (isCameraOpen && videoRef.current && streamRef.current) {
      videoRef.current.srcObject = streamRef.current
      videoRef.current.play().catch(() => {})
    }
  }, [isCameraOpen])

  function handleFile(nextFile) {
    setError('')
    if (!nextFile) return
    if (!acceptedTypes.includes(nextFile.type)) {
      setError('Please upload a JPG, PNG, or WEBP image.')
      return
    }
    if (nextFile.size > maxSizeMB * 1024 * 1024) {
      setError(`Image must be smaller than ${maxSizeMB} MB.`)
      return
    }
    const objectUrl = URL.createObjectURL(nextFile)
    const image = new Image()
    image.onload = () => {
      URL.revokeObjectURL(objectUrl)
      setFile(nextFile)
      onImageSelect?.(nextFile)
    }
    image.onerror = () => {
      URL.revokeObjectURL(objectUrl)
      setError('This image could not be read. Please choose another file.')
    }
    image.src = objectUrl
  }

  function handleDrop(event) {
    event.preventDefault()
    setIsDragging(false)
    handleFile(event.dataTransfer.files?.[0])
  }

  async function openCamera() {
    setError('')
    if (!navigator.mediaDevices?.getUserMedia) {
      setError('Camera access is not supported in this browser. Please upload a photo instead.')
      return
    }

    try {
      const stream = await navigator.mediaDevices.getUserMedia({
        video: { facingMode: { ideal: 'user' } },
        audio: false,
      })
      streamRef.current = stream
      setIsCameraOpen(true)
    } catch (cameraError) {
      setError(cameraError?.name === 'NotAllowedError'
        ? 'Camera access was denied. Allow camera access and try again, or upload a photo instead.'
        : 'We could not open your camera. Please try again or upload a photo instead.')
    }
  }

  function closeCamera() {
    stopCamera()
    setIsCameraOpen(false)
  }

  function capturePhoto() {
    const video = videoRef.current
    if (!video?.videoWidth || !video?.videoHeight) {
      setError('The camera is still starting. Please wait a moment and try again.')
      return
    }

    const canvas = document.createElement('canvas')
    canvas.width = video.videoWidth
    canvas.height = video.videoHeight
    canvas.getContext('2d')?.drawImage(video, 0, 0, canvas.width, canvas.height)
    canvas.toBlob((blob) => {
      if (!blob) {
        setError('We could not capture the photo. Please try again.')
        return
      }
      const capturedFile = new File([blob], `try-on-camera-${Date.now()}.jpg`, { type: 'image/jpeg' })
      closeCamera()
      handleFile(capturedFile)
    }, 'image/jpeg', 0.92)
  }

  function removeImage() {
    setFile(null)
    setError('')
    if (inputRef.current) inputRef.current.value = ''
    onRemove?.()
  }

  return (
    <div className={`space-y-3 ${className}`}>
      <input ref={inputRef} type="file" accept=".jpg,.jpeg,.png,.webp,image/jpeg,image/png,image/webp" className="sr-only" onChange={(event) => handleFile(event.target.files?.[0])} />
      {preview ? (
        <div className="relative overflow-hidden rounded-md border border-line bg-surface">
          <img src={preview} alt="Selected upload preview" className="aspect-[4/3] w-full object-cover" />
          <div className="absolute right-3 top-3 flex gap-2">
            <Button size="sm" variant="secondary" icon={Camera} onClick={openCamera}>Take photo</Button>
            <Button size="sm" variant="secondary" icon={RefreshCw} onClick={() => inputRef.current?.click()}>Replace</Button>
            <button type="button" onClick={removeImage} className="inline-flex size-9 items-center justify-center rounded-md bg-surface text-muted shadow-sm hover:text-danger" aria-label="Remove selected image"><X size={17} aria-hidden="true" /></button>
          </div>
        </div>
      ) : (
        <div onDragOver={(event) => { event.preventDefault(); setIsDragging(true) }} onDragLeave={() => setIsDragging(false)} onDrop={handleDrop} className={`flex min-h-64 w-full flex-col items-center justify-center rounded-md border border-dashed px-6 py-10 text-center transition-colors ${isDragging ? 'border-accent bg-accent-soft' : 'border-line-strong bg-surface'}`}>
          <span className="mb-4 inline-flex size-12 items-center justify-center rounded-full bg-accent-soft text-accent"><ImagePlus size={22} aria-hidden="true" /></span>
          <span className="font-semibold text-ink">Add a photo of yourself</span>
          <span className="mt-2 text-sm text-muted">JPG, PNG, or WEBP up to {maxSizeMB} MB</span>
          <div className="mt-5 flex flex-col gap-3 sm:flex-row">
            <Button variant="outline" icon={Upload} onClick={() => inputRef.current?.click()}>Upload photo</Button>
            <Button icon={Camera} onClick={openCamera}>Take photo</Button>
          </div>
          <span className="mt-4 text-xs text-muted">You can also drag and drop an image here.</span>
        </div>
      )}
      {isCameraOpen ? <div className="rounded-md border border-line bg-surface p-4"><div className="overflow-hidden rounded-md bg-ink"><video ref={videoRef} autoPlay muted playsInline className="aspect-[4/3] w-full object-cover" aria-label="Live camera preview" /></div><p className="mt-3 text-sm text-muted">Position yourself in good light, then capture your photo.</p><div className="mt-4 flex flex-wrap gap-3"><Button icon={Camera} onClick={capturePhoto}>Capture photo</Button><Button variant="outline" onClick={closeCamera}>Cancel</Button></div></div> : null}
      {error ? <p className="text-sm text-danger" role="alert">{error}</p> : null}
    </div>
  )
}

export default ImageUploader
