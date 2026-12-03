import React from 'react';
import {formatMoney} from '../../lib/lab-helpers';

export interface GroceryProduct {
  id: string;
  name: string;
  size: string;
  price: number;
  department: string;
}

export interface CartRecord {
  id: string;
  product: string;
  qty: number;
  substitution: string;
}

interface ProductTileProps {
  product: GroceryProduct;
  cartLine?: CartRecord;
  busy: boolean;
  errorText?: string;
  onOpenProduct: (productId: string) => void;
  onQuickAdd: (productId: string) => void;
  onChangeQty: (productId: string, delta: number) => void;
}

export function ProductTile({
  product,
  cartLine,
  busy,
  errorText,
  onOpenProduct,
  onQuickAdd,
  onChangeQty,
}: ProductTileProps) {
  return (
    <article
      data-lab-item={product.id}
      className="flex min-h-[216px] flex-col justify-between rounded-lg border border-stone-200 bg-white p-5 transition-colors hover:border-stone-300"
    >
      <div>
        <a
          href={`#product-${product.id}`}
          data-lab-control="open"
          onClick={(e) => {
            e.preventDefault();
            onOpenProduct(product.id);
          }}
          className="block text-base font-semibold leading-snug text-stone-900 hover:text-emerald-800 hover:underline focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-emerald-700"
        >
          {product.name}
        </a>
        <p className="mt-1 text-sm text-stone-600">{product.size}</p>
      </div>

      <div className="mt-6">
        <div className="flex items-center justify-between gap-3">
          <span className="text-lg font-semibold tabular-nums text-stone-900">
            {formatMoney(product.price)}
          </span>

          {!cartLine ? (
            <button
              type="button"
              data-lab-control="add"
              disabled={busy}
              onClick={() => onQuickAdd(product.id)}
              className="rounded-md bg-emerald-800 px-4 py-2 text-sm font-medium text-white transition-colors hover:bg-emerald-900 disabled:cursor-not-allowed disabled:bg-stone-300 whitespace-nowrap shrink-0"
            >
              Add
            </button>
          ) : (
            <div className="inline-flex items-center gap-2 rounded-md border border-emerald-800 bg-emerald-50/50 px-1.5 py-1">
              <button
                type="button"
                aria-label="Decrease quantity"
                data-lab-control="decrease"
                disabled={busy}
                onClick={() => onChangeQty(product.id, -1)}
                className="flex h-7 w-7 items-center justify-center rounded text-base font-semibold text-emerald-900 hover:bg-emerald-100 disabled:cursor-not-allowed disabled:opacity-50"
              >
                −
              </button>
              <span className="min-w-[1.5rem] text-center text-sm font-semibold tabular-nums text-stone-900">
                {cartLine.qty}
              </span>
              <button
                type="button"
                aria-label="Increase quantity"
                data-lab-control="increase"
                disabled={busy || cartLine.qty >= 20}
                onClick={() => onChangeQty(product.id, 1)}
                className="flex h-7 w-7 items-center justify-center rounded text-base font-semibold text-emerald-900 hover:bg-emerald-100 disabled:cursor-not-allowed disabled:opacity-50"
              >
                +
              </button>
            </div>
          )}
        </div>

        {errorText ? (
          <p role="alert" className="mt-2 text-xs font-medium text-red-700">
            {errorText}
          </p>
        ) : null}
      </div>
    </article>
  );
}
