const cds = require('@sap/cds')
const test = cds.test(__dirname + '/..')

let srv, Connections, Findings

beforeAll(async () => {
  srv = await cds.connect.to('PartitioningService')
  ;({ Connections, Findings } = srv.entities)
})

// ---------------------------------------------------------------------------
// Password masking
// ---------------------------------------------------------------------------
describe('Password masking', () => {
  it('should not expose password on read', async () => {
    const id = cds.utils.uuid()
    // Insert directly into the DB (bypasses handlers) to seed data with a password
    await INSERT.into('Connections').entries({
      ID: id,
      alias: 'test-pw-mask',
      host: 'hana.local',
      port: 39015,
      username: 'TESTUSER',
      password: 'super-secret',
      status: 'active',
      createdAt: new Date().toISOString(),
      modifiedAt: new Date().toISOString()
    })

    // Read through service (triggers after READ handler)
    const result = await srv.run(SELECT.from(Connections).where({ ID: id }))
    expect(result).toHaveLength(1)
    expect(result[0]).not.toHaveProperty('password')
  })

  it('should not expose password on single entity read', async () => {
    const id = cds.utils.uuid()
    await INSERT.into('Connections').entries({
      ID: id,
      alias: 'test-single',
      host: 'hana.local',
      port: 39015,
      username: 'USER2',
      password: 'another-secret',
      status: 'active',
      createdAt: new Date().toISOString(),
      modifiedAt: new Date().toISOString()
    })

    const result = await srv.run(SELECT.one.from(Connections).where({ ID: id }))
    expect(result).toBeDefined()
    expect(result).not.toHaveProperty('password')
  })
})

// ---------------------------------------------------------------------------
// Deactivation / deletion guard
// ---------------------------------------------------------------------------
describe('Connection deactivation', () => {
  it('should block DELETE of active connection', async () => {
    const id = cds.utils.uuid()
    await INSERT.into('Connections').entries({
      ID: id,
      alias: 'active-conn',
      host: 'hana.local',
      port: 39015,
      username: 'DELUSER',
      password: 'pwd',
      status: 'active',
      createdAt: new Date().toISOString(),
      modifiedAt: new Date().toISOString()
    })

    const deleteQuery = DELETE.from(Connections).where({ ID: id })
    await expect(srv.run(deleteQuery)).rejects.toMatchObject({ message: expect.stringMatching(/active/i) })
  })

  it('should allow DELETE of inactive connection', async () => {
    const id = cds.utils.uuid()
    await INSERT.into('Connections').entries({
      ID: id,
      alias: 'inactive-conn',
      host: 'hana.local',
      port: 39015,
      username: 'DELUSER2',
      password: 'pwd',
      status: 'inactive',
      createdAt: new Date().toISOString(),
      modifiedAt: new Date().toISOString()
    })

    const deleteQuery = DELETE.from(Connections).where({ ID: id })
    await expect(srv.run(deleteQuery)).resolves.toBeDefined()
  })
})

// ---------------------------------------------------------------------------
// Findings payload validation
// ---------------------------------------------------------------------------
describe('Findings payload validation', () => {
  it('should reject invalid JSON payload', async () => {
    const insertQuery = INSERT.into(Findings).entries({
      sessionTimestamp: new Date().toISOString(),
      hanaSid: 'HDB',
      findingType: 'candidate',
      payload: 'this is not valid JSON {{{'
    })
    await expect(srv.run(insertQuery)).rejects.toMatchObject({
      message: expect.stringMatching(/valid JSON/i)
    })
  })

  it('should accept valid JSON payload and persist it', async () => {
    const id = cds.utils.uuid()
    const validPayload = JSON.stringify({ tables: ['MARA', 'BKPF'], count: 2 })
    const insertQuery = INSERT.into(Findings).entries({
      ID: id,
      sessionTimestamp: new Date().toISOString(),
      hanaSid: 'HDB',
      findingType: 'recommendation',
      payload: validPayload
    })
    await expect(srv.run(insertQuery)).resolves.toBeDefined()

    // Verify via service read
    const stored = await srv.run(SELECT.one.from(Findings).where({ ID: id }))
    expect(stored).toBeDefined()
    expect(stored.payload).toBe(validPayload)
  })

  it('should reject missing payload', async () => {
    const insertQuery = INSERT.into(Findings).entries({
      sessionTimestamp: new Date().toISOString(),
      hanaSid: 'HDB',
      findingType: 'skew'
      // payload intentionally omitted
    })
    await expect(srv.run(insertQuery)).rejects.toBeDefined()
  })
})
