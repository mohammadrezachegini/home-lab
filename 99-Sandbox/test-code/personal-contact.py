import json
import os
import functools
from datetime import datetime


def log_action(func):
    """
    Decorator that logs every add/delete action with a timestamp.
    Uses functools.wraps to preserve the original function's metadata.
    """
    @functools.wraps(func)
    def wrapper(*args, **kwargs):
        timestamp = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        result = func(*args, **kwargs)
        action_target = args[1] if len(args) > 1 else "unknown"
        label = action_target.name if hasattr(action_target, "name")\
            else str(action_target)
        print(f"  [{timestamp}] LOG -> {func.__name__}() called on '{label}'")
        return result
    return wrapper
        

class Contact:
    """
    Represents a single contact.

    Attributes:
        name  (str)       : Full name
        phone (str)       : Phone number
        email (str)       : Email address
        tags  (set)       : A set of tags — sets auto-deduplicate (e.g. {"friend", "work"})
    """
    
    def __init__(self, name: str, phone: str, email: str, *tags: set):
        """
        *tags uses *args so callers can pass any number of tags:
            Contact("Reza", "604-000-0000", "reza@email.com", "friend", "dev", "friend")
        The set() call silently deduplicates them.
        """
        self.name = name.strip()
        self.phone = phone.strip()
        self.email = email.strip().lower()
        self.tags = set(tags)
    
    def add_tags(self, *new_tags: str):
        """Add one or more tags at any time. Duplicates are ignored by the set."""
        self.tags.update(new_tags)
        
    def to_dict(self) -> dict:
        """Serialize to a plain dict so json.dump() can handle it."""
        return {
            "name": self.name,
            "phone": self.phone,
            "email": self.email,
            "tags": list(self.tags)
        }
        
    @classmethod    
    def from_dict(cls, data: dict) -> "Contact":
        contact = cls(data["name"], data["phone"], data["email"],
                      *data.get("tags", []))
        return contact
    
    def __repr__(self) -> str:
        tags_str = ", ".join(sorted(self.tags)) if self.tags else "-"
        return (
            f"  Name:  {self.name}\n"
            f"  Phone:  {self.phone}\n"
            f"  Email:  {self.email}\n"
            f"  Tags:  {tags_str}"
        )


class ContactBook:
    """
    Manages a collection of Contact objects.

    Internally uses a dict keyed by lowercased name for O(1) lookup:
        self._contacts = { "reza": Contact(...), "alice": Contact(...) }
    """
    
    def __init__(self, filepath: str = "contacts.json"):
        self._contacts: dict[str, Contact] = {}
        self.filepath = filepath
        self.load()
    
    @log_action
    def add(self, contact: Contact) -> None:
        """
        Add a contact. Overwrites if name already exists.
        @log_action fires after the function runs and prints a log line.
        """
        
        key = contact.name.lower()
        self._contacts[key] = contact
        print(f"  ✅ Contact '{contact.name}' added.")
    
    @log_action
    def delete(self, name: str) -> None:
        """
        Delete a contact by name (case-insensitive).
        @log_action receives `name` (a str) as the action target.
        """
        key = name.lower()
        if key in self._contacts:
            del self._contacts[key]
            print(f"  🗑️  Contact '{name}' deleted.")
        else:
            print(f"  ⚠️  Contact '{name}' not found.")
          
    def search(self, *queries: str, case_sensitive: bool = False, field: str = "name") -> list[Contact]:
        """
        Flexible search using *args and **kwargs style:

            book.search("Reza")
            book.search("Reza", "Alice", case_sensitive=True)
            book.search("dev", field="tags")

        Args:
            *queries        : One or more search terms
            case_sensitive  : Whether the match is case-sensitive (default: False)
            field           : Which field to search — "name", "email", "phone", or "tags"

        Returns:
            List of matching Contact objects
        """
        results = []
        for contact in self._contacts.values():
            if field == "tags":
                haystack_values = contact.tags
            else:
                raw = getattr(contact, field, "")
                haystack_values = {raw}
            
            for query in queries:
                q = query if case_sensitive else query.lower()
                for value in haystack_values:
                    v = value if case_sensitive else value.lower()
                    if q in v:
                        results.append(contact)
                        break
        return results
    
    def list_all(self) -> None:
        if not self._contacts:
            print("  📭 Contact book is empty.")
            return
        print(f"\n 📒 All Contacts ({len(self._contacts)} total)\n " + "-" * 40)
        for contact in sorted(self._contacts.values(), 
                              key=lambda c: c.name.lower()):
            print(contact)
            print("  " + "─" * 40)
    
    def save(self) -> None:
        """Serialize all contacts to JSON and write to disk."""
        data = [c.to_dict() for c in self._contacts.values()]
        with open(self.filepath, "w") as f:
            json.dump(data, f, indent=2)
        print(f"  💾 '{len(data)}' Contacts saved to '{self.filepath}'.")

    def load(self) -> None:
        
        """Load contacts from JSON if the file exists."""
        if not os.path.exists(self.filepath):
            return
        with open(self.filepath, "r") as f:
            data = json.load(f)
        for item in data:
            contact = Contact.from_dict(item)
            self._contacts[contact.name.lower()] = contact
        print(f"  📂 '{len(data)}' Contacts loaded from '{self.filepath}'.")


def print_menu():
    print("""
╔══════════════════════════════════╗
║       📖 Contact Book CLI        ║
╠══════════════════════════════════╣
║  1. Add contact                  ║
║  2. Delete contact               ║
║  3. Search contacts              ║
║  4. List all contacts            ║
║  5. Save to file                 ║
║  6. Exit (auto-saves)            ║
╚══════════════════════════════════╝""")
    
    
def get_input(prompt: str, required: bool = True) -> str:
    while True:
        val = input(prompt).strip()
        if val or not required:
            return val
        print("  ⚠️  This field is required. Please enter a value.")


def run_cli():
    book = ContactBook()
    
    while True:
        print_menu()
        choice = get_input("  Choose an option ( 1-6 ): ")
    
        if choice == "1":
            print("\n  ── Add New Contact ──")
            name = get_input("  Name  : ")
            phone = get_input("  Phone : ")
            email = get_input("  Email : ")
            tags_raw = get_input("  Tags (comma-separated, optional): ", required=False)
            tags = [t.strip() for t in tags_raw.split(",") if t.strip()]
            contact = Contact(name, phone, email, *tags)
            book.add(contact)
        
        elif choice == "2":
            print("\n  ── Delete Contact ──")
            name = get_input("  Enter the name of the contact to delete: ")
            book.delete(name)
        
        elif choice == "3":
            print("\n  ── Search Contacts ──")
            query = get_input("  Search query: ")
            field = get_input("  Search field (name/email/phone/tags): ", required= False) or "name"
            cs_raw = get_input("  Case-sensitive? [y/N]: ", required= False) or "n"
            case_sensitive = cs_raw == "y"
            
            results = book.search(query, case_sensitive=case_sensitive, field=field)
            if results:
                print(f"\n  🔍 Found {len(results)} result(s):\n  " + "─" * 40)
                for c in results:
                    print(c)
                    print("  " + "─" * 40)
            else:
                print("  🔍 No contacts matched your search.")
            
        elif choice == "4":
            book.list_all()
            
        elif choice == "5":
            book.save()
        
        elif choice == "6":
            book.save()
            print("\n  👋 Goodbye!\n")
            break
        
        else:
            print("  ⚠️  Invalid option. Please choose 1–6.")
        

if __name__ == "__main__":
    run_cli()