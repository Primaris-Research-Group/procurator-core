import {defineComponent, h, PropType} from 'vue';

export interface RadioOption {
  id: string;
  label: string;
  sublabel?: string;
}

export const CustomRadioGroup = defineComponent({
  name: 'CustomRadioGroup',
  props: {
    groupLabel: {
      type: String,
      required: true,
    },
    options: {
      type: Array as PropType<RadioOption[]>,
      required: true,
    },
    modelValue: {
      type: String,
      default: '',
    },
    columns: {
      type: Number,
      default: 2,
    },
  },
  emits: ['update:modelValue'],
  setup(props, {emit}) {
    const selectOption = (id: string) => {
      emit('update:modelValue', id);
    };

    return () =>
      h(
        'div',
        {
          role: 'radiogroup',
          'aria-label': props.groupLabel,
          class:
            props.columns === 1
              ? 'grid grid-cols-1 gap-2.5'
              : 'grid grid-cols-1 gap-3 sm:grid-cols-2',
        },
        props.options.map((opt) => {
          const checked = props.modelValue === opt.id;
          return h(
            'div',
            {
              key: opt.id,
              role: 'radio',
              'aria-checked': checked ? 'true' : 'false',
              tabindex: 0,
              'data-lab-control': 'choose',
              'data-lab-item': opt.id,
              class: [
                'relative flex items-center gap-3 rounded-lg border px-4 py-3.5 transition-colors select-none focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-sky-700',
                checked
                  ? 'border-sky-800 bg-sky-50/70 text-slate-900'
                  : 'border-slate-300 bg-white text-slate-800 hover:border-slate-400',
              ],
              onKeydown: (e: KeyboardEvent) => {
                if (e.key === ' ' || e.key === 'Enter') {
                  e.preventDefault();
                  selectOption(opt.id);
                }
              },
            },
            [
              h(
                'span',
                {
                  'aria-hidden': 'true',
                  class: [
                    'pointer-events-none flex h-4 w-4 shrink-0 items-center justify-center rounded-full border',
                    checked
                      ? 'border-sky-800 bg-sky-800'
                      : 'border-slate-400 bg-white',
                  ],
                },
                checked
                  ? [h('span', {class: 'h-1.5 w-1.5 rounded-full bg-white'})]
                  : [],
              ),
              h('div', {class: 'pointer-events-none min-w-0 flex-1'}, [
                h('span', {class: 'block text-sm font-medium'}, opt.label),
                opt.sublabel
                  ? h(
                      'span',
                      {class: 'block text-xs text-slate-500'},
                      opt.sublabel,
                    )
                  : null,
              ]),
              // Child drawn over the entire option (position: absolute; inset: 0) that takes the press
              h('span', {
                class: 'absolute inset-0 z-10 cursor-pointer rounded-lg',
                onClick: () => {
                  selectOption(opt.id);
                },
              }),
            ],
          );
        }),
      );
  },
});
