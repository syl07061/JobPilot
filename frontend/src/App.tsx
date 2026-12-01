import HomePage from './pages/HomePage'
import { ToastProvider } from './components/Toast'

export default function App() {
  return <ToastProvider><HomePage /></ToastProvider>
}
