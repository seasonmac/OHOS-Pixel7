import assert from 'node:assert/strict'

// Only accept a successful response to the exact request, with no intervening request.
export function dispatch(log,pid,id,method) {
 const lines=log.split('\n').filter(s=>s.includes('WsServer OnMessage:') || s.includes('ProtocolHandler::SendResponse:'))
 const matches=lines.flatMap((line,i)=>{
  const m=line.match(/WsServer OnMessage: (\{.*\})$/)
  if(!m) return []
  const req=JSON.parse(m[1])
  return req.id===id && req.method===method ? [i] : []
 })
 assert.equal(matches.length,1,'missing or ambiguous protocol request')
 const i=matches[0]
 const fields=line=>line.trim().split(/\s+/)
 const request=fields(lines[i])
 assert(lines[i+1]?.endsWith('ProtocolHandler::SendResponse: success'),'no matching success')
 const reply=fields(lines[i+1])
 assert(request[2]===pid && reply[2]===pid && request[3]!==pid,'unexpected socket identity')
 return {socket:request[3],responder:reply[3]}
}
