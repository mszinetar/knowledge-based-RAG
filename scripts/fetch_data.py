import os
import wikipediaapi

os.makedirs("docs", exist_ok=True)

wiki = wikipediaapi.Wikipedia('UniversityRagProject/1.0 (student@example.com)', 'en')

tech_pages = {
    "typescript.txt": "TypeScript",
    "python.txt": "Python (programming language)",
    "javascript.txt": "JavaScript",
    "react.txt": "React (software)",
    "nextjs.txt": "Next.js",
    "tailwindcss.txt": "Tailwind CSS",
    "fastapi.txt": "FastAPI",
    "nodejs.txt": "Node.js",
    "express.txt": "Express.js",
    "postgresql.txt": "PostgreSQL",
    "sqlalchemy.txt": "SQLAlchemy",
    "docker.txt": "Docker (software)",
    "redis.txt": "Redis",
    "prisma.txt": "Prisma (ORM)" 
}

print("Fetching Docs..\n")

for filename, title in tech_pages.items():
    if filename == "prisma.txt":
        with open(f"docs/{filename}", "w", encoding="utf-8") as f:
            f.write("Prisma is a next-generation ORM for Node.js and TypeScript. It is used to query databases like PostgreSQL, MySQL, and SQLite. Prisma provides a type-safe database client and works seamlessly with frameworks like Express.js and Next.js.")
        print(f"Saved unique: {filename}")
        continue

    page = wiki.page(title)
    
    if page.exists():
        with open(f"docs/{filename}", "w", encoding="utf-8") as f:
            f.write(page.summary)
        print(f"Saved: {filename}")
    else:
        print(f"Failed: {title}")

print("\nFetched all.")