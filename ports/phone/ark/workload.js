function profileBatch(seed) {
  let value = seed
  for (let i = 0; i < 200000; i++) value = (value + i) % 100003
  return value
}
function profileSlices() {
  let result = 0
  const start = Date.now()
  do {
    result = profileBatch(result)
  } while (Date.now() - start < 800)
  return result
}
globalThis.batchResult = profileSlices()
