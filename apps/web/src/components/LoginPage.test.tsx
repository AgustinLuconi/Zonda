import { cleanup, fireEvent, render, screen } from '@testing-library/react'
import { afterEach, describe, expect, it, vi } from 'vitest'
import { ApiError } from '../lib/api'
import { LoginPage } from './LoginPage'

function fillAndSubmit() {
  fireEvent.change(screen.getByLabelText('Email'), { target: { value: 'a@b.com' } })
  fireEvent.change(screen.getByLabelText('Contraseña'), { target: { value: 'clave-larga-1' } })
  fireEvent.click(screen.getByRole('button', { name: 'Ingresar' }))
}

afterEach(cleanup)

describe('LoginPage', () => {
  it('llama a onLogin con lo que se escribió', async () => {
    const onLogin = vi.fn().mockResolvedValue(undefined)
    render(<LoginPage onLogin={onLogin} />)
    fillAndSubmit()
    expect(onLogin).toHaveBeenCalledWith('a@b.com', 'clave-larga-1')
  })

  it('muestra un error claro si la contraseña está mal', async () => {
    const onLogin = vi.fn().mockRejectedValue(new ApiError(401, 'x'))
    render(<LoginPage onLogin={onLogin} />)
    fillAndSubmit()
    expect((await screen.findByRole('alert')).textContent).toBe('Email o contraseña incorrectos.')
  })
})
