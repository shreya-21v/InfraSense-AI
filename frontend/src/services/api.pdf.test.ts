import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import {
  downloadUnifiedReportPdf,
  extractPdfFilename,
  getUnifiedReportPdfBlob,
  triggerBlobDownload,
} from './api'

describe('PDF download API service and helpers', () => {
  beforeEach(() => {
    vi.restoreAllMocks()
  })

  afterEach(() => {
    vi.restoreAllMocks()
  })

  describe('extractPdfFilename', () => {
    it('extracts quoted filename from Content-Disposition header', () => {
      const header = 'attachment; filename="infrasense-feasibility-report-custom-1.pdf"'
      expect(extractPdfFilename(header, 'assessment-1')).toBe('infrasense-feasibility-report-custom-1.pdf')
    })

    it('extracts unquoted filename from Content-Disposition header', () => {
      const header = 'attachment; filename=custom-report.pdf'
      expect(extractPdfFilename(header, 'assessment-1')).toBe('custom-report.pdf')
    })

    it('extracts and decodes RFC 5987 / RFC 6266 UTF-8 encoded filename*', () => {
      const header = "attachment; filename*=UTF-8''infrasense%20report%202026.pdf"
      expect(extractPdfFilename(header, 'assessment-1')).toBe('infrasense report 2026.pdf')
    })

    it('sanitizes dangerous path and control characters in filename', () => {
      const header = 'attachment; filename="../../secrets/bad:file?.pdf"'
      const filename = extractPdfFilename(header, 'assessment-1')
      expect(filename).not.toContain('/')
      expect(filename).not.toContain('\\')
      expect(filename).not.toContain(':')
      expect(filename).not.toContain('?')
      expect(filename.endsWith('.pdf')).toBe(true)
    })

    it('falls back to safe default filename when Content-Disposition is missing or empty', () => {
      expect(extractPdfFilename(null, 'assessment-xyz-123')).toBe(
        'infrasense-feasibility-report-assessment-xyz-123.pdf',
      )
      expect(extractPdfFilename('', 'assessment-xyz-123')).toBe(
        'infrasense-feasibility-report-assessment-xyz-123.pdf',
      )
    })

    it('sanitizes fallback ID when fallback filename is generated', () => {
      const filename = extractPdfFilename(null, 'evil/id\\with;bad"chars')
      expect(filename).toBe('infrasense-feasibility-report-evil_id_with_bad_chars.pdf')
    })
  })

  describe('getUnifiedReportPdfBlob', () => {
    it('requests the correct endpoint and returns binary blob and filename', async () => {
      const mockBlob = new Blob(['%PDF-1.4 mock content'], { type: 'application/pdf' })
      const mockResponse = {
        ok: true,
        status: 200,
        headers: new Headers({
          'content-type': 'application/pdf',
          'content-disposition': 'attachment; filename="infrasense-feasibility-report-test-123.pdf"',
        }),
        blob: vi.fn().mockResolvedValue(mockBlob),
      }
      const fetchSpy = vi.spyOn(globalThis, 'fetch').mockResolvedValue(mockResponse as unknown as Response)

      const result = await getUnifiedReportPdfBlob('test-123')

      expect(fetchSpy).toHaveBeenCalledWith(
        '/api/v2/assessments/test-123/report/pdf',
        expect.objectContaining({
          headers: { Accept: 'application/pdf' },
        }),
      )
      expect(result.blob).toBe(mockBlob)
      expect(result.filename).toBe('infrasense-feasibility-report-test-123.pdf')
    })

    it('URL-encodes assessment ID in the request path', async () => {
      const mockBlob = new Blob(['%PDF-1.4'], { type: 'application/pdf' })
      const mockResponse = {
        ok: true,
        status: 200,
        headers: new Headers(),
        blob: vi.fn().mockResolvedValue(mockBlob),
      }
      const fetchSpy = vi.spyOn(globalThis, 'fetch').mockResolvedValue(mockResponse as unknown as Response)

      await getUnifiedReportPdfBlob('test/id with spaces')

      expect(fetchSpy).toHaveBeenCalledWith(
        '/api/v2/assessments/test%2Fid%20with%20spaces/report/pdf',
        expect.anything(),
      )
    })

    it('handles 404 response with structured detail message', async () => {
      const mockResponse = {
        ok: false,
        status: 404,
        json: vi.fn().mockResolvedValue({ detail: 'Assessment not found.' }),
      }
      vi.spyOn(globalThis, 'fetch').mockResolvedValue(mockResponse as unknown as Response)

      await expect(getUnifiedReportPdfBlob('missing-id')).rejects.toThrow('Assessment not found.')
    })

    it('handles server failure with fallback status message', async () => {
      const mockResponse = {
        ok: false,
        status: 500,
        json: vi.fn().mockRejectedValue(new Error('HTML 500')),
      }
      vi.spyOn(globalThis, 'fetch').mockResolvedValue(mockResponse as unknown as Response)

      await expect(getUnifiedReportPdfBlob('server-error')).rejects.toThrow('Request failed (500)')
    })
  })

  describe('triggerBlobDownload', () => {
    it('creates object URL, triggers anchor click, removes element, and revokes URL', () => {
      const createObjectURLMock = vi.fn().mockReturnValue('blob:mock-url-123')
      const revokeObjectURLMock = vi.fn()
      window.URL.createObjectURL = createObjectURLMock
      window.URL.revokeObjectURL = revokeObjectURLMock

      const clickMock = vi.fn()
      const appendChildSpy = vi.spyOn(document.body, 'appendChild')
      const removeChildSpy = vi.spyOn(document.body, 'removeChild')

      const createElementSpy = vi.spyOn(document, 'createElement').mockImplementation((tagName: string) => {
        const element = document.createElementNS('http://www.w3.org/1999/xhtml', tagName) as HTMLAnchorElement
        if (tagName.toLowerCase() === 'a') {
          element.click = clickMock
        }
        return element
      })

      const blob = new Blob(['test-pdf'], { type: 'application/pdf' })
      triggerBlobDownload(blob, 'report-1.pdf')

      expect(createObjectURLMock).toHaveBeenCalledWith(blob)
      expect(appendChildSpy).toHaveBeenCalled()
      expect(clickMock).toHaveBeenCalledTimes(1)
      expect(removeChildSpy).toHaveBeenCalled()
      expect(revokeObjectURLMock).toHaveBeenCalledWith('blob:mock-url-123')

      createElementSpy.mockRestore()
      appendChildSpy.mockRestore()
      removeChildSpy.mockRestore()
    })
  })

  describe('downloadUnifiedReportPdf', () => {
    it('orchestrates PDF blob retrieval and browser download trigger', async () => {
      const mockBlob = new Blob(['%PDF-1.4'], { type: 'application/pdf' })
      const mockResponse = {
        ok: true,
        status: 200,
        headers: new Headers({
          'content-disposition': 'attachment; filename="infrasense-feasibility-report-orch.pdf"',
        }),
        blob: vi.fn().mockResolvedValue(mockBlob),
      }
      vi.spyOn(globalThis, 'fetch').mockResolvedValue(mockResponse as unknown as Response)

      window.URL.createObjectURL = vi.fn().mockReturnValue('blob:mock-orch-url')
      window.URL.revokeObjectURL = vi.fn()
      const clickMock = vi.fn()
      vi.spyOn(document, 'createElement').mockImplementation((tagName: string) => {
        const element = document.createElementNS('http://www.w3.org/1999/xhtml', tagName) as HTMLAnchorElement
        if (tagName.toLowerCase() === 'a') {
          element.click = clickMock
        }
        return element
      })

      const result = await downloadUnifiedReportPdf('orch-id')

      expect(result.filename).toBe('infrasense-feasibility-report-orch.pdf')
      expect(clickMock).toHaveBeenCalledTimes(1)
      expect(window.URL.revokeObjectURL).toHaveBeenCalledWith('blob:mock-orch-url')
    })
  })
})
