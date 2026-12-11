package main

import (
	"errors"
	"os"
	"path/filepath"
	"testing"
)

func TestArenaCollisionPreservesExistingOutputs(t *testing.T) {
	for _, name := range []string{"diagnostic-arena.jsonl", "diagnostic-groups.jsonl"} {
		t.Run(name, func(t *testing.T) {
			dir := t.TempDir()
			want := map[string]string{"diagnostic-models.json": "prior model\n", name: "prior evidence\n"}
			for file, contents := range want {
				if err := os.WriteFile(filepath.Join(dir, file), []byte(contents), 0600); err != nil {
					t.Fatal(err)
				}
			}
			if err := run("arena", dir); !errors.Is(err, os.ErrExist) {
				t.Fatalf("want existing-file error, got %v", err)
			}
			entries, err := os.ReadDir(dir)
			if err != nil || len(entries) != len(want) {
				t.Fatalf("reservation left unexpected files: %v, %v", entries, err)
			}
			for file, contents := range want {
				got, err := os.ReadFile(filepath.Join(dir, file))
				if err != nil || string(got) != contents {
					t.Fatalf("%s changed: %q, %v", file, got, err)
				}
			}
		})
	}
}
