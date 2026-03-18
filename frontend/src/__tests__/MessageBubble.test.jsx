import React from 'react'
import { render, screen } from '@testing-library/react'
import { describe, it, expect } from 'vitest'
import MessageBubble from '../components/Chat/MessageBubble.jsx'

const userMsg = {
  id: '1',
  role: 'user',
  text: 'What are the top features requested?',
  response_text: null,
  citations: [],
  freshness_warnings: [],
  error: null,
}

const assistantMsg = {
  id: '2',
  role: 'assistant',
  text: 'Here are the top features.',
  response_text: 'Here are the top features.',
  citations: [{ index: 1, source_name: 'JIRA_JSD', title: 'Ticket A', url: null, available: true }],
  freshness_warnings: [],
  error: null,
}

const assistantNoCitations = {
  ...assistantMsg,
  id: '3',
  citations: [],
}

const assistantWithWarnings = {
  ...assistantMsg,
  id: '4',
  freshness_warnings: [{ source_name: 'SALESFORCE', last_run_at: null }],
}

const assistantWithError = {
  ...assistantMsg,
  id: '5',
  response_text: null,
  error: 'Something went wrong.',
}

describe('MessageBubble', () => {
  it('user message renders right-aligned bubble', () => {
    const { container } = render(<MessageBubble message={userMsg} />)
    const bubble = screen.getByTestId('message-bubble-user')
    expect(bubble).toBeInTheDocument()
    expect(bubble.className).toContain('justify-end')
  })

  it('assistant message renders response_text', () => {
    render(<MessageBubble message={assistantMsg} />)
    expect(screen.getByTestId('message-bubble-assistant')).toBeInTheDocument()
    expect(screen.getByText('Here are the top features.')).toBeInTheDocument()
  })

  it('no-citations warning shown when citations are empty', () => {
    render(<MessageBubble message={assistantNoCitations} />)
    expect(screen.getByTestId('message-no-citations-warning')).toBeInTheDocument()
  })

  it('freshness warning banner shown when warnings present', () => {
    render(<MessageBubble message={assistantWithWarnings} />)
    expect(screen.getByTestId('freshness-warning-banner')).toBeInTheDocument()
  })

  it('error state: error text shown, response text not shown', () => {
    render(<MessageBubble message={assistantWithError} />)
    expect(screen.getByTestId('message-error-text')).toBeInTheDocument()
    expect(screen.getByText('Something went wrong.')).toBeInTheDocument()
    expect(screen.queryByText('Here are the top features.')).not.toBeInTheDocument()
  })
})
