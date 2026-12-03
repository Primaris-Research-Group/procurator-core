import {createRoot} from 'react-dom/client';
import '../../index.css';
import {GroceryApp} from './GroceryApp';

createRoot(document.getElementById('root')!).render(<GroceryApp />);
