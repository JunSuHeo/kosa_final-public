// Replaces the target hook, which loads button permissions from its API.
// Extra toolbar labels come from the screen being rendered (see Toolbar in blocks.tsx).
export let extraToolbarLabels: string[] = []
export function setExtraToolbarLabels(labels: string[]) {
  extraToolbarLabels = labels
}

export function useScreenButtonPermissions(_pgmId: string | null) {
  const labels = extraToolbarLabels
  return {
    permissions: {
      inq: true, newBtn: true, save: true, del: true, excel: true,
      add1: !!labels[0], add2: !!labels[1], add3: !!labels[2], add4: !!labels[3], add5: !!labels[4],
      add1Label: labels[0] ?? "", add2Label: labels[1] ?? "", add3Label: labels[2] ?? "",
      add4Label: labels[3] ?? "", add5Label: labels[4] ?? "",
    },
    loading: false,
    error: null,
    refetch: async () => {},
  }
}
