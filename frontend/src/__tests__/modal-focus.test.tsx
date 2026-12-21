import { useState } from "react";
import { describe, it, expect } from "vitest";
import { render, screen, fireEvent } from "@testing-library/react";
import { Modal, Input } from "../components/ui";

function ControlledModalHarness() {
  const [open, setOpen] = useState(true);
  const [fullName, setFullName] = useState("");
  const [email, setEmail] = useState("");
  const [phone, setPhone] = useState("");

  return (
    <Modal open={open} onClose={() => setOpen(false)} title="Add Customer">
      <Input
        label="Full Name"
        value={fullName}
        onChange={(e) => setFullName(e.target.value)}
      />
      <Input
        label="Email"
        value={email}
        onChange={(e) => setEmail(e.target.value)}
      />
      <Input
        label="Phone"
        value={phone}
        onChange={(e) => setPhone(e.target.value)}
      />
    </Modal>
  );
}

describe("Modal input focus stability", () => {
  it("preserves focus on Full Name, Email, and Phone across multiple keystrokes", () => {
    render(<ControlledModalHarness />);

    const fullNameInput = screen.getByLabelText("Full Name");
    fullNameInput.focus();
    expect(document.activeElement).toBe(fullNameInput);

    fireEvent.change(fullNameInput, { target: { value: "A" } });
    expect(document.activeElement).toBe(fullNameInput);
    fireEvent.change(fullNameInput, { target: { value: "Alice" } });
    expect(document.activeElement).toBe(fullNameInput);

    const emailInput = screen.getByLabelText("Email");
    emailInput.focus();
    fireEvent.change(emailInput, { target: { value: "alice@example.com" } });
    expect(document.activeElement).toBe(emailInput);

    const phoneInput = screen.getByLabelText("Phone");
    phoneInput.focus();
    fireEvent.change(phoneInput, { target: { value: "555-0100" } });
    expect(document.activeElement).toBe(phoneInput);
  });
});
