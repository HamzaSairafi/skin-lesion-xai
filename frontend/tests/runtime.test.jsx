import React from 'react'
import { render, screen } from '@testing-library/react'
import { expect, test } from 'vitest'

test('compiles JSX and renders into the test DOM', () => {
  render(<main>LesionCAM</main>)
  expect(screen.getByRole('main').textContent).toBe('LesionCAM')
})
