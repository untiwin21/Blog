const byId = id => document.getElementById(id)
const upload = byId('upload')
const settings = byId('settings-form')
const states = {
  upload: '원본 업로드 필요', queued: '작업 대기', starting: '실행 환경 확인',
  transcribing: '원본 음성 인식', analyzing: '발언 검토 및 편집 계획 작성',
  rendering: 'MP4 렌더링', pdf: '강의 PDF 작성 및 검수', blog: '블로그 초안 작성 및 검수',
  waiting: '설정 필요', failed: '작업 중단', ready: '결과 준비 완료',
}
const files = {
  mp4: '편집 영상 MP4', 'ko.srt': '한국어 자막 SRT', 'en.srt': '영어 자막 SRT',
  'lecture.pdf': '강의 PDF', 'blog.md': '교재형 블로그 초안', 'thumbnail.jpg': '썸네일',
  'youtube.txt': 'YouTube 제목 · 설명 · 챕터', analysis: '분석 보고서 JSON',
  'final-timeline': '최종 영상 타임라인 JSON', timeline: '편집 계획 JSON', transcript: '타임스탬프 포함 원본 스크립트',
  'blog-status': '블로그 공개 심사 상태',
  'export-check': 'MP4 검수 기록', 'pdf-review': 'PDF 검수 기록',
}
let active = null
let lastRender = ''
let refreshBusy = false
let postUpload = false

async function request(path, options) {
  const response = await fetch(path, options)
  if (response.status === 204) return
  const data = await response.json()
  if (!response.ok) throw new Error(data.error)
  return data
}

function post(path, value) {
  return request(path, {
    method: 'POST',
    ...(value ? { body: JSON.stringify(value), headers: { 'Content-Type': 'application/json' } } : {}),
  })
}

function time(seconds) {
  return new Date(seconds * 1000).toISOString().slice(11, 19)
}

function setKind() {
  const lecture = upload.elements.kind.value === 'lecture'
  const source = upload.elements.source
  source.accept = lecture ? '.pdf' : '.pdf,.md,.txt'
  upload.elements.recording.required = lecture
  byId('recording-field').hidden = byId('language-field').hidden = !lecture
}
upload.elements.kind.addEventListener('change', setKind)
setKind()

byId('new-project').addEventListener('click', () => {
  active = null
  byId('project').hidden = true
  byId('upload-panel').hidden = false
  refresh()
})

upload.addEventListener('submit', async event => {
  event.preventDefault()
  const status = byId('upload-status')
  const submit = upload.querySelector('button')
  const { kind, recording, source, language } = upload.elements
  const isLecture = kind.value === 'lecture'
  submit.disabled = true
  status.textContent = '원본을 로컬 작업 폴더로 복사하고 있습니다.'
  try {
    const { id } = await post('/api/jobs', {
      kind: kind.value, subject: (isLecture ? recording.files[0] : source.files[0]).name.slice(0, 160),
      language: language.value,
    })
    const path = '/api/jobs/' + id
    await request(path + '/source', { method: 'PUT', body: source.files[0] })
    if (isLecture) await request(path + '/recording', { method: 'PUT', body: recording.files[0] })
    await post(path + '/run')
    active = id
    postUpload = true
    upload.reset()
    setKind()
    status.textContent = ''
    await refresh()
  } catch (error) {
    status.textContent = error.message
  } finally {
    submit.disabled = false
  }
})

byId('retry').addEventListener('click', async () => {
  const button = byId('retry')
  button.disabled = true
  try {
    await post('/api/jobs/' + active + '/run')
    await refresh()
  } catch (error) {
    byId('job-status').textContent = error.message
  } finally {
    button.disabled = false
  }
})

settings.addEventListener('submit', async event => {
  event.preventDefault()
  const button = settings.querySelector('button')
  button.disabled = true
  try {
    await post('/api/settings', Object.fromEntries(new FormData(settings)))
    byId('settings-status').textContent = '설정을 저장했습니다. 대기 중인 작업은 프로젝트에서 다시 실행하세요.'
  } catch (error) {
    byId('settings-status').textContent = error.message
  } finally {
    button.disabled = false
  }
})

function listItem(text) {
  const item = document.createElement('li')
  item.textContent = text
  return item
}

async function loadTimeline(path, id) {
  const plan = await request(path + '/timeline')
  if (active !== id) return
  const entries = [
    ...plan.approved_cuts.map(row => [row.start, '침묵 제거 · ' + time(row.end)]),
    ...plan.highlights.map(row => [row.start, '화면 강조 · ' + row.text]),
    ...(plan.narrations ?? []).map(row => [row.start, '보충 음성 예정 · ' + row.text]),
    ...(plan.scenes ?? []).map(row => [row.start, '공학 시각화 · ' + row.concept + ' · ' + row.reason]),
    ...(plan.inserts ?? []).map(row => [row.at, '독립 설명 장면 · ' + row.title + ' · ' + row.seconds + '초']),
    ...plan.chapters.map(row => [row.start, '챕터 · ' + row.title]),
  ].sort(([a], [b]) => a - b)
  byId('timeline-events').replaceChildren(...entries.map(([at, label]) => listItem(time(at) + ' · ' + label)))
  byId('timeline').hidden = false
}

async function loadReview(path, id) {
  const report = await request(path + '/analysis')
  if (active !== id) return
  byId('scope').textContent = report.technical_review_scope + ' · 검토 발언 ' + report.reviewed_segments + '개'
  const pitch = report.acoustic?.pitch_hz_median_estimate
  const pause = report.acoustic?.silence_seconds
  byId('feedback').textContent = report.delivery_review + (Number.isFinite(pause)
    ? ' · 침묵 ' + pause + '초' + (Number.isFinite(pitch) ? ' · 음높이 중앙값 추정 ' + pitch + ' Hz' : '')
    : '')
  for (const entry of report.caption_proposals ?? []) {
    if (!entry.applied) continue
    byId('feedback').textContent += ' · 교정 ' + time(entry.start) + ' ' + entry.original + ' → ' + entry.proposal
  }
  const findings = report.findings.map(row => {
    const item = document.createElement('article')
    const heading = document.createElement('h4')
    heading.textContent = time(row.start) + ' · ' + row.title
    const detail = document.createElement('p')
    detail.textContent = row.reason + ' · PDF ' + row.page + '쪽 “' + row.evidence + '”'
    const proposal = document.createElement('p')
    proposal.textContent = '검토할 수정안 · ' + row.correction
    item.append(heading, detail, proposal)
    return item
  })
  byId('findings').replaceChildren(...findings)
  byId('review').hidden = false
}

async function showJob(job) {
  const path = '/api/jobs/' + job.id
  byId('project').hidden = false
  byId('upload-panel').hidden = true
  byId('subject').textContent = job.subject
  byId('job-status').textContent = states[job.state] + (job.error ? ' · ' + job.error : '')
  byId('retry').hidden = !['waiting', 'failed'].includes(job.state)
  const hasMovie = job.files.includes('mp4')
  byId('preview').hidden = !hasMovie
  if (hasMovie) {
    for (const [element, suffix] of [['original', 'original'], ['edited', 'mp4']]) {
      const player = byId(element)
      if (player.getAttribute('src') !== path + '/' + suffix) player.src = path + '/' + suffix
    }
  }
  byId('results').hidden = !job.files.length
  byId('files').replaceChildren(...job.files.map(key => {
    const item = listItem('')
    const link = document.createElement('a')
    link.href = path + '/' + key
    link.textContent = files[key]
    link.download = key.includes('.') || key === 'mp4' ? (key === 'mp4' ? 'lecture.mp4' : key) : key + '.json'
    item.append(link)
    return item
  }))
  byId('timeline').hidden = byId('review').hidden = true
  const checks = []
  if (job.files.includes('timeline')) checks.push(loadTimeline(path, job.id))
  if (job.files.includes('analysis')) checks.push(loadReview(path, job.id))
  if (job.files.includes('export-check')) checks.push(request(path + '/export-check').then(result => {
    if (active === job.id && result.status === 'partial') {
      byId('job-status').textContent += ' · 렌더링 일부 실패 (보충 음성 ' + result.failed_narration.length + '개)'
    }
  }))
  await Promise.all(checks)
}

async function refresh() {
  if (refreshBusy) return
  refreshBusy = true
  try {
    const jobs = (await request('/api/jobs')).filter(job => job.state !== 'upload')
    if (postUpload && !jobs.some(job => job.id === active)) return
    postUpload = false
    const signature = JSON.stringify({ jobs, active })
    if (signature === lastRender) return
    byId('project-list').replaceChildren(...jobs.map(job => {
      const item = listItem('')
      const button = document.createElement('button')
      button.type = 'button'
      button.textContent = job.subject + ' · ' + states[job.state]
      if (job.id === active) button.setAttribute('aria-current', 'true')
      button.addEventListener('click', () => { active = job.id; refresh() })
      item.append(button)
      return item
    }))
    const job = jobs.find(row => row.id === active)
    if (job) await showJob(job)
    lastRender = signature
    byId('connection').textContent = '원본과 결과는 이 PC에 저장됩니다.'
  } catch (error) {
    byId('connection').textContent = error.message
  } finally {
    refreshBusy = false
  }
}

async function inspectEnvironment() {
  const list = byId('components')
  list.replaceChildren(listItem('설치 상태를 확인하는 중입니다.'))
  try {
    const health = await request('/api/health')
    list.replaceChildren(...health.checks.map(check => listItem(check.name + ' · ' +
      (check.status === 'ready' ? '준비됨' : check.help))))
  } catch (error) {
    list.replaceChildren(listItem(error.message))
  }
}
byId('check-environment').addEventListener('click', inspectEnvironment)

async function initialize() {
  const token = window.location.hash.slice(1)
  if (token) {
    history.replaceState(null, '', '/')
    await request('/api/session', { method: 'POST', headers: { Authorization: 'Bearer ' + token } })
  }
  const configuration = await request('/api/settings')
  for (const field of ['model', 'whisper', 'font']) settings.elements[field].value = configuration[field] || ''
  byId('workspace').hidden = false
  await refresh()
  void inspectEnvironment()
  setInterval(refresh, 2000)
}

initialize().catch(error => { byId('connection').textContent = error.message })
