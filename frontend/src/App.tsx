import React, { useMemo, useRef, useState } from 'react'
import axios from 'axios'

const apiBase = import.meta.env.VITE_API_BASE_URL || 'http://localhost:8000'

type PresignResp = {
  url: string
  fields: Record<string, string>
  bucket: string
  key: string
  publicUrl: string
}

type ProcessResp = {
  output_s3_key: string
  output_s3_url: string
  ad_space_hex: string
}

export default function App() {
  const [inputUrl, setInputUrl] = useState('')
  const [uploading, setUploading] = useState(false)
  const [processing, setProcessing] = useState(false)
  const [outputUrl, setOutputUrl] = useState<string | null>(null)
  const [adHex, setAdHex] = useState<string | null>(null)
  const fileRef = useRef<HTMLInputElement | null>(null)

  async function presign(filename: string, contentType: string): Promise<PresignResp> {
    const { data } = await axios.post(`${apiBase}/presign-upload`, { filename, contentType })
    return data
  }

  async function uploadToS3(presignData: PresignResp, file: File): Promise<string> {
    const form = new FormData()
    Object.entries(presignData.fields).forEach(([k, v]) => form.append(k, v))
    form.append('Content-Type', file.type)
    form.append('file', file)
    const resp = await fetch(presignData.url, { method: 'POST', body: form })
    if (!resp.ok) throw new Error('Upload failed')
    return presignData.publicUrl
  }

  async function onClickUpload() {
    try {
      const file = fileRef.current?.files?.[0]
      if (!file) return
      setUploading(true)
      const pre = await presign(file.name, file.type || 'video/mp4')
      const publicUrl = await uploadToS3(pre, file)
      setInputUrl(publicUrl)
    } catch (e: any) {
      alert(e?.message || 'Upload error')
    } finally {
      setUploading(false)
    }
  }

  async function onClickProcess() {
    if (!inputUrl) return alert('Provide input S3 URL or upload a file first')
    try {
      setProcessing(true)
      const { data } = await axios.post<ProcessResp>(`${apiBase}/process`, { input_video_url: inputUrl })
      setOutputUrl(data.output_s3_url)
      setAdHex(data.ad_space_hex)
    } catch (e: any) {
      alert(e?.message || 'Processing error')
    } finally {
      setProcessing(false)
    }
  }

  const canProcess = useMemo(() => !!inputUrl && !uploading && !processing, [inputUrl, uploading, processing])

  return (
    <div style={{ maxWidth: 900, margin: '40px auto', fontFamily: 'Inter, system-ui, sans-serif' }}>
      <h2>Golf Ad Space Processor</h2>
      <p>Upload a putt video or enter an S3/HTTP URL, then process to render the mowed "Advertising" text.</p>

      <div style={{ display: 'grid', gap: 16, gridTemplateColumns: '1fr' }}>
        <div style={{ border: '1px solid #ddd', padding: 16, borderRadius: 8 }}>
          <h3>Input</h3>
          <div style={{ display: 'flex', gap: 12, alignItems: 'center' }}>
            <input type="file" accept="video/*" ref={fileRef} />
            <button onClick={onClickUpload} disabled={uploading}>{uploading ? 'Uploading…' : 'Upload to S3'}</button>
          </div>
          <div style={{ marginTop: 12 }}>
            <input
              type="text"
              placeholder="Or paste an S3/HTTP video URL"
              value={inputUrl}
              onChange={(e) => setInputUrl(e.target.value)}
              style={{ width: '100%', padding: 8 }}
            />
          </div>
          <div style={{ marginTop: 12 }}>
            <button onClick={onClickProcess} disabled={!canProcess}>{processing ? 'Processing…' : 'Process Video'}</button>
          </div>
        </div>

        <div style={{ border: '1px solid #ddd', padding: 16, borderRadius: 8 }}>
          <h3>Output</h3>
          {!outputUrl && <p>No output yet.</p>}
          {outputUrl && (
            <div style={{ display: 'grid', gap: 12 }}>
              <video src={outputUrl} controls style={{ width: '100%', maxHeight: 480, background: '#000' }} />
              {adHex && (
                <div>
                  <span>Ad Space color: </span>
                  <span style={{ fontWeight: 600 }}>{adHex}</span>
                  <span
                    style={{ display: 'inline-block', width: 16, height: 16, background: adHex, marginLeft: 8, verticalAlign: 'middle', border: '1px solid #ccc' }}
                  />
                </div>
              )}
              <div>
                <a href={outputUrl} download target="_blank" rel="noreferrer">
                  <button>Download from S3</button>
                </a>
              </div>
            </div>
          )}
        </div>
      </div>
    </div>
  )
}

