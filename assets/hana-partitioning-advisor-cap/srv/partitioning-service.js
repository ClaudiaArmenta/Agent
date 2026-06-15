const cds = require('@sap/cds')

module.exports = class PartitioningService extends cds.ApplicationService {
  async init() {

    const { Connections, Findings } = this.entities

    // -----------------------------------------------------------------------
    // R-07 — Password masking: scrub password from every read response
    // -----------------------------------------------------------------------
    this.after('READ', Connections, (connections) => {
      const rows = Array.isArray(connections) ? connections : [connections]
      for (const row of rows) {
        if (row && 'password' in row) delete row.password
      }
    })

    // -----------------------------------------------------------------------
    // R-07 — Block DELETE of active connections
    // -----------------------------------------------------------------------
    this.before('DELETE', Connections, async (req) => {
      // req.params is populated for OData key-based delete (e.g. DELETE /Connections(ID))
      // req.query.DELETE.where is used for CQL-based delete
      let id = req.params?.[0]?.ID ?? req.params?.[0]

      // Fallback: extract ID from where clause for CQL-style DELETE
      if (!id && req.query?.DELETE?.where) {
        const where = req.query.DELETE.where
        // where = [ { ref: ['ID'] }, '=', { val: '<uuid>' } ]
        const valEntry = where.find(w => w?.val !== undefined)
        id = valEntry?.val
      }

      if (!id) return // Can't determine ID — let CAP handle 404

      const conn = await SELECT.one.from(Connections).columns('ID', 'status').where({ ID: id })
      if (!conn) return req.reject(404, `Connection ${id} not found`)
      if (conn.status === 'active') {
        return req.reject(409, 'Cannot delete an active connection. Deactivate it first.')
      }
    })

    // -----------------------------------------------------------------------
    // R-07 — Bound action: deactivateConnection
    // -----------------------------------------------------------------------
    this.on('deactivateConnection', Connections, async (req) => {
      const { ID } = req.params[0] ?? {}
      if (!ID) return req.reject(400, 'Connection ID is required')

      const n = await UPDATE(Connections, ID)
        .where({ status: { '!=': 'inactive' } })
        .with({ status: 'inactive' })

      if (!n) {
        const conn = await SELECT.one.from(Connections).where({ ID })
        if (!conn) return req.reject(404, `Connection ${ID} not found`)
        return conn
      }

      const updated = await SELECT.one.from(Connections).where({ ID })
      if (updated && 'password' in updated) delete updated.password
      return updated
    })

    // -----------------------------------------------------------------------
    // Findings payload validation — must be valid JSON; findingType must be enum
    // -----------------------------------------------------------------------
    const VALID_FINDING_TYPES = ['candidate', 'recommendation', 'skew', 'alert']

    this.before('CREATE', Findings, (req) => {
      const { payload, findingType } = req.data

      if (findingType && !VALID_FINDING_TYPES.includes(findingType)) {
        return req.reject(400, `Findings.findingType must be one of: ${VALID_FINDING_TYPES.join(', ')}`)
      }
      if (!payload) return req.reject(400, 'Findings.payload is required')
      try {
        const parsed = JSON.parse(payload)
        // Normalize: store as re-serialized compact JSON
        req.data.payload = JSON.stringify(parsed)
      } catch {
        return req.reject(400, 'Findings.payload must be valid JSON')
      }
    })

    return super.init()
  }
}
