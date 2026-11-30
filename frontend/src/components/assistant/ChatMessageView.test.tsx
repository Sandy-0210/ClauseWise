/**
 * Step 8.4 — an assistant answer on screen: [n] markers become buttons to their source, the sources list shows the
 * document, page and passage, and text from documents or the AI is only ever shown as text (never run as HTML).
 */
import { cleanup, render, screen, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { describe, expect, it, vi } from 'vitest'
import type { ChatMessage, ChatSource } from '@/types'
import { ChatMessageView } from './ChatMessageView'

const SOURCE: ChatSource = {
  index: 1, contractId: 3, contractTitle: 'Flat lease — Indiranagar', documentId: 8, fileName: 'lease.pdf', pageNumber: 4,
  snippet: 'Either party may end this lease by giving two (2) months notice in writing.', score: 0.82,
}

function answer(content: string, extra: Partial<ChatMessage> = {}): ChatMessage {
  return { id: 11, role: 'assistant', content, sources: [SOURCE], grounded: true, feedback: null, createdAt: '2026-11-24T10:00:00Z', ...extra }
}

function show(message: ChatMessage, highlightedSource: number | null = null) {
  const handlers = { onCite: vi.fn(), onOpenSource: vi.fn(), onFeedback: vi.fn() }
  render(<ChatMessageView message={message} highlightedSource={highlightedSource} {...handlers} />)
  return handlers
}

describe('citations', () => {
  it('turns [1] into a button for source 1, and leaves a number with no source as plain text', async () => {
    const { onCite } = show(answer('You need **two months** notice [1]. See also [7].'))
    const user = userEvent.setup()
    await user.click(screen.getByRole('button', { name: 'Source 1' }))
    expect(onCite).toHaveBeenCalledWith(1)
    expect(screen.queryByRole('button', { name: 'Source 7' })).toBeNull() // the AI made up [7]: no link to nowhere
    expect(screen.getByText(/See also \[7\]\./)).toBeTruthy()
    expect(screen.getByText('two months').tagName).toBe('STRONG')
  })

  it('lists each source with its contract, page and passage; clicking one opens it', async () => {
    const { onOpenSource } = show(answer('Two months [1].'), 1)
    const sources = screen.getByText('Sources').parentElement!
    const card = within(sources).getByRole('button')
    expect(card.textContent).toContain('Flat lease — Indiranagar')
    expect(card.textContent).toContain('p. 4')
    expect(card.textContent).toContain('two (2) months notice')
    expect(card.className).toContain('ring-2') // the source the user just clicked in the text is highlighted
    await userEvent.setup().click(card)
    expect(onOpenSource).toHaveBeenCalledWith(SOURCE)
  })

  it('shows "- " lines as a bulleted list', () => {
    show(answer('Risks:\n- Auto renewal [1]\n- No cap on liability'))
    const items = screen.getAllByRole('listitem').filter((li) => !li.id) // the source cards are list items too
    expect(items.map((li) => li.textContent)).toEqual(['Auto renewal 1', 'No cap on liability'])
  })

  it('never runs text as HTML: a script or image tag is shown as plain text', () => {
    const evil = '<img src=x onerror="alert(1)"> <script>alert(2)</script> [1]'
    const { container } = render(<ChatMessageView message={answer(evil)} highlightedSource={null} onCite={() => {}} onOpenSource={() => {}} />)
    expect(container.querySelector('img')).toBeNull()
    expect(container.querySelector('script')).toBeNull()
    expect(container.textContent).toContain('<img src=x onerror="alert(1)">')
  })
})

describe('the rest of an answer', () => {
  it('an answer without evidence has no sources list', () => {
    show(answer("I couldn't find this in your contracts.", { grounded: false, sources: [] }))
    expect(screen.queryByText('Sources')).toBeNull()
    expect(screen.queryByRole('button', { name: /^Source / })).toBeNull()
  })

  it('says when the answer was stopped before it finished', () => {
    show(answer('Two mon', { stopped: true }))
    expect(screen.getByText('Stopped before finishing')).toBeTruthy()
  })

  it('thumbs up / down: pressing the chosen one again takes it back', async () => {
    const user = userEvent.setup()
    const first = show(answer('Two months [1].'))
    await user.click(screen.getByRole('button', { name: 'Helpful' }))
    expect(first.onFeedback).toHaveBeenLastCalledWith('up')
    cleanup() // draw the same answer again, this time already marked helpful

    const again = show(answer('Two months [1].', { feedback: 'up' }))
    expect(screen.getByRole('button', { name: 'Helpful' }).getAttribute('aria-pressed')).toBe('true')
    await user.click(screen.getByRole('button', { name: 'Helpful' }))
    expect(again.onFeedback).toHaveBeenLastCalledWith(null)
    await user.click(screen.getByRole('button', { name: 'Not helpful' }))
    expect(again.onFeedback).toHaveBeenLastCalledWith('down')
  })

  it('copies the answer as plain text, keeping the [n] markers', async () => {
    const user = userEvent.setup()
    const writeText = vi.spyOn(navigator.clipboard, 'writeText')
    show(answer('You need **two months** notice [1].'))
    await user.click(screen.getByRole('button', { name: 'Copy answer' }))
    expect(writeText).toHaveBeenCalledWith('You need two months notice [1].')
  })

  it("shows the user's own question as typed, as text", () => {
    render(<ChatMessageView message={{ ...answer('**not bold** [1]'), role: 'user' }} highlightedSource={null} onCite={() => {}} onOpenSource={() => {}} />)
    expect(screen.getByText('**not bold** [1]')).toBeTruthy()
    expect(screen.queryByRole('button', { name: 'Source 1' })).toBeNull()
  })
})
