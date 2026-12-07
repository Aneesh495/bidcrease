package main

import (
	"context"
	"errors"
	"flag"
	"fmt"
	"log/slog"
	"net/http"
	"os"
	"os/signal"
	"syscall"
	"time"

	"github.com/Aneesh495/bidcrease/internal/auction"
	"github.com/Aneesh495/bidcrease/internal/catalog"
	"github.com/Aneesh495/bidcrease/internal/room"
	"github.com/Aneesh495/bidcrease/internal/transport"
)

func run() error {
	address := flag.String("addr", "127.0.0.1:8080", "HTTP listen address")
	data := flag.String("data", "data", "historical archive directory")
	web := flag.String("web", "web", "compiled web assets directory")
	runtime := flag.String("rooms", "runtime", "persistent room directory")
	diagnostic := flag.String("diagnostic", "", "opt-in synthetic auction pack path")
	bidder := flag.String("bidder", "", "trained model for the diagnostic pack")
	flag.Parse()
	if flag.NArg() != 0 {
		return fmt.Errorf("unexpected positional argument %q", flag.Arg(0))
	}
	if *bidder != "" && *diagnostic == "" {
		return errors.New("-bidder requires -diagnostic")
	}
	archive, err := catalog.Load(*data)
	if err != nil {
		return err
	}
	rooms, err := room.Open(*runtime)
	if err != nil {
		return err
	}
	api := transport.API{Catalog: archive, Rooms: rooms, Web: *web}
	if *diagnostic != "" {
		pack, err := loadPack(*diagnostic)
		if err != nil {
			return err
		}
		if *bidder != "" {
			f, err := os.Open(*bidder)
			if err != nil {
				return err
			}
			var model auction.Bidder
			err = catalog.Decode(f, &model)
			f.Close()
			if err != nil {
				return err
			}
			pack.Bidder = &model
			if err = pack.Validate(); err != nil {
				return err
			}
		}
		api.Diagnostic = &pack
	}
	srv := &http.Server{Addr: *address, Handler: api.Handler(), ReadHeaderTimeout: 5 * time.Second, ReadTimeout: 10 * time.Second,
		WriteTimeout: 12 * time.Second, IdleTimeout: 25 * time.Second, MaxHeaderBytes: 16 << 10}
	ctx, cancel := signal.NotifyContext(context.Background(), os.Interrupt, syscall.SIGTERM)
	defer cancel()
	go func() {
		<-ctx.Done()
		deadline, stop := context.WithTimeout(context.Background(), 5*time.Second)
		defer stop()
		_ = srv.Shutdown(deadline)
	}()
	go func() {
		tick := time.NewTicker(650 * time.Millisecond)
		defer tick.Stop()
		for {
			select {
			case <-ctx.Done():
				return
			case <-tick.C:
				for _, id := range rooms.RoomIDs() {
					err := rooms.StepBots(id)
					if err != nil && !errors.Is(err, room.ErrStale) {
						slog.Warn("bot action skipped", "error", err)
					}
				}
			}
		}
	}()
	fmt.Printf("Bidcrease at http://%s\n", *address)
	err = srv.ListenAndServe()
	if errors.Is(err, http.ErrServerClosed) {
		return nil
	}
	return err
}
func loadPack(path string) (auction.Pack, error) {
	f, err := os.Open(path)
	if err != nil {
		return auction.Pack{}, err
	}
	defer f.Close()
	var p auction.Pack
	if err = catalog.Decode(f, &p); err == nil {
		err = p.Validate()
	}
	return p, err
}
func main() {
	if err := run(); err != nil {
		slog.Error("bidcrease stopped", "error", err)
		os.Exit(1)
	}
}
