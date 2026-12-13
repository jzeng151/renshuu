export function releaseMicrophone(stream: MediaStream) {
  for (const track of stream.getTracks()) track.stop()
}

export function record(stream: MediaStream, onAudio: (audio: Blob) => void) {
  try {
    const options = MediaRecorder.isTypeSupported?.('audio/webm') ? { mimeType: 'audio/webm' } : undefined
    const recorder = new MediaRecorder(stream, options)
    const chunks: Blob[] = []
    recorder.ondataavailable = event => chunks.push(event.data)
    recorder.onstop = () => {
      releaseMicrophone(stream)
      onAudio(new Blob(chunks, { type: recorder.mimeType || 'audio/webm' }))
    }
    recorder.start()
    return recorder
  } catch (error) {
    releaseMicrophone(stream)
    throw error
  }
}

export function discardRecording(recorder: MediaRecorder | null) {
  if (!recorder) return
  recorder.onstop = null
  if (recorder.state !== 'inactive') recorder.stop()
  releaseMicrophone(recorder.stream)
}
