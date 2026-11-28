export async function renderSupplement(title: string, explanation: string, source: string, seconds: number) {
  if (!title || !explanation || !source || ![6, 10, 15].includes(seconds)) {
    throw new Error('영상 제목, 설명, 출처와 길이를 확인하세요.')
  }
  const canvas = document.createElement('canvas')
  canvas.width = 1280
  canvas.height = 720
  const context = canvas.getContext('2d')
  if (!context || typeof canvas.captureStream !== 'function' || typeof MediaRecorder === 'undefined') {
    throw new Error('이 브라우저는 영상 내보내기를 지원하지 않습니다. 최신 Chrome 또는 Edge에서 실행하세요.')
  }
  const format = ['video/mp4', 'video/webm;codecs=vp8', 'video/webm'].find(type => MediaRecorder.isTypeSupported(type))
  if (!format) throw new Error('지원되는 동영상 형식이 없습니다.')
  const lines = (text: string, max: number) => {
    const result: string[] = []
    for (const paragraph of text.split('\n')) {
      let line = ''
      for (const char of paragraph) {
        if (line && context.measureText(line + char).width > max) {
          result.push(line.trim())
          line = ''
        }
        line += char
      }
      if (line.trim()) result.push(line.trim())
    }
    return result
  }
  context.fillStyle = '#0f2d36'
  context.fillRect(0, 0, 1280, 720)
  const write = (text: string, y: number, size: number, color: string, bold = false) => {
    context.fillStyle = color
    context.font = (bold ? 'bold ' : '') + size + 'px system-ui, sans-serif'
    context.fillText(text, 82, y, 1116)
  }
  write('강의 보충 설명', 93, 27, '#aaedca', true)
  context.strokeStyle = '#4d796b'
  context.beginPath()
  context.moveTo(82, 127)
  context.lineTo(1198, 127)
  context.stroke()
  context.font = 'bold 58px system-ui, sans-serif'
  const heading = lines(title, 1100)
  context.font = '43px system-ui, sans-serif'
  const body = lines(explanation, 1100)
  if (heading.length > 2 || body.length > 5) throw new Error('영상 한 장에 들어가도록 제목이나 보충 문구를 줄여 주세요.')
  heading.forEach((line, n) => write(line, 220 + n * 67, 58, '#ffffff', true))
  body.forEach((line, n) => write(line, 340 + n * 53, 43, '#e0f4e9'))
  write(source, 655, 25, '#aaedca')

  const stream = canvas.captureStream(15)
  try {
    const recorder = new MediaRecorder(stream, { mimeType: format, videoBitsPerSecond: 2200000 })
    const chunks: Blob[] = []
    const done = new Promise<Blob>((resolve, reject) => {
      recorder.ondataavailable = (event) => { if (event.data.size) chunks.push(event.data) }
      recorder.onerror = () => reject(new Error('영상 인코딩에 실패했습니다.'))
      recorder.onstop = () => {
        const blob = new Blob(chunks, { type: recorder.mimeType })
        if (blob.size) resolve(blob)
        else reject(new Error('인코딩한 영상이 비어 있습니다.'))
      }
    })
    const foot = context.getImageData(0, 697, 1280, 23)
    const started = performance.now()
    recorder.start(500)
    const tick = window.setInterval(() => {
      context.putImageData(foot, 0, 697)
      context.fillStyle = '#aaedca'
      context.fillRect(0, 710, 1280 * Math.min(1, (performance.now() - started) / (seconds * 1000)), 10)
    }, 100)
    const stop = window.setTimeout(() => { if (recorder.state !== 'inactive') recorder.stop() }, seconds * 1000)
    try {
      return await done
    } finally {
      window.clearInterval(tick)
      window.clearTimeout(stop)
    }
  } finally {
    stream.getTracks().forEach(track => track.stop())
  }
}
