package main

import "testing"

func TestCheckOpenable(t *testing.T) {
	for _, ok := range []string{
		"https://myaccount.google.com/apppasswords",
		"https://myaccount.google.com/signinoptions/twosv",
		"https://support.google.com/accounts/answer/185833",
		"https://mail.google.com/mail/?authuser=me%40gmail.com#all/18c2f3a",
	} {
		if err := checkOpenable(ok); err != nil {
			t.Errorf("%s refused: %v", ok, err)
		}
	}
	for _, bad := range []string{
		"http://myaccount.google.com/apppasswords",
		"https://evil.example/apppasswords",
		"https://myaccount.google.com.evil.example/",
		"https://user@myaccount.google.com/",
		"https://myaccount.google.com:8443/",
		"file:///etc/passwd",
		"javascript:alert(1)",
	} {
		if checkOpenable(bad) == nil {
			t.Errorf("%s allowed", bad)
		}
	}
}
