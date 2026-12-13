// agepw-interop: Gegenprobe der pytlock-Kennwortschicht mit der age-Referenz-
// bibliothek (filippo.io/age). Nur für Tests, wird in der Release-CI gebaut.
//
//	agepw-interop enc <kennwortdatei>   stdin (Klartext) -> stdout (age)
//	agepw-interop dec <kennwortdatei>   stdin (age) -> stdout (Klartext)
package main

import (
	"fmt"
	"io"
	"os"

	"filippo.io/age"
)

func main() {
	if len(os.Args) != 3 {
		fmt.Fprintln(os.Stderr, "usage: agepw-interop enc|dec <passfile>")
		os.Exit(2)
	}
	pw, err := os.ReadFile(os.Args[2])
	check(err)
	switch os.Args[1] {
	case "enc":
		r, err := age.NewScryptRecipient(string(pw))
		check(err)
		r.SetWorkFactor(10)
		w, err := age.Encrypt(os.Stdout, r)
		check(err)
		_, err = io.Copy(w, os.Stdin)
		check(err)
		check(w.Close())
	case "dec":
		id, err := age.NewScryptIdentity(string(pw))
		check(err)
		r, err := age.Decrypt(os.Stdin, id)
		check(err)
		_, err = io.Copy(os.Stdout, r)
		check(err)
	default:
		os.Exit(2)
	}
}

func check(err error) {
	if err != nil {
		fmt.Fprintln(os.Stderr, err)
		os.Exit(1)
	}
}
