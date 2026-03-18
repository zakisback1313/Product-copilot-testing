import React from 'react'
import { render, screen, fireEvent } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { describe, it, expect, vi } from 'vitest'
import ChatInput from '../components/Chat/ChatInput.jsx'

describe('ChatInput', () => {
  it('renders without crashing', () => {
    render(<ChatInput value="" disabled={false} onSubmit={() => {}} onChange={() => {}} />)
    expect(screen.getByTestId('chat-input-textarea')).toBeInTheDocument()
    expect(screen.getByTestId('chat-input-submit-button')).toBeInTheDocument()
  })

  it('submit button is disabled when value is empty', () => {
    render(<ChatInput value="" disabled={false} onSubmit={() => {}} onChange={() => {}} />)
    expect(screen.getByTestId('chat-input-submit-button')).toBeDisabled()
  })

  it('submit button is disabled when disabled prop is true', () => {
    render(<ChatInput value="some text" disabled={true} onSubmit={() => {}} onChange={() => {}} />)
    expect(screen.getByTestId('chat-input-submit-button')).toBeDisabled()
  })

  it('submit button is enabled when value is non-empty and disabled=false', () => {
    render(<ChatInput value="hello" disabled={false} onSubmit={() => {}} onChange={() => {}} />)
    expect(screen.getByTestId('chat-input-submit-button')).not.toBeDisabled()
  })

  it('Enter key triggers onSubmit', async () => {
    const onSubmit = vi.fn()
    const user = userEvent.setup()
    render(<ChatInput value="test query" disabled={false} onSubmit={onSubmit} onChange={() => {}} />)
    const textarea = screen.getByTestId('chat-input-textarea')
    await user.click(textarea)
    await user.keyboard('{Enter}')
    expect(onSubmit).toHaveBeenCalledTimes(1)
  })

  it('character counter is visible', () => {
    render(<ChatInput value="hello" disabled={false} onSubmit={() => {}} onChange={() => {}} />)
    expect(screen.getByText(/5\/500/)).toBeInTheDocument()
  })

  it('submit is disabled when value exceeds 500 chars', () => {
    const longValue = 'a'.repeat(501)
    render(<ChatInput value={longValue} disabled={false} onSubmit={() => {}} onChange={() => {}} />)
    expect(screen.getByTestId('chat-input-submit-button')).toBeDisabled()
  })
})
