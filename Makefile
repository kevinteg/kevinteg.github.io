.PHONY: all check install-hooks resume writing pages assets clean serve

all: assets pages resume writing

# Before a push to main, which deploys: build from nothing, then read the output and
# look for anything private (tools/check_site.py). It runs on the owner's Mac only.
check:
	/usr/bin/python3 -B tools/test_check_site.py
	$(MAKE) clean
	$(MAKE) all
	/usr/bin/python3 -B tools/check_site.py

# The pre-push hook, a copy and never a link: make check fails without it.
install-hooks:
	install -m 755 tools/pre-push "$$(git rev-parse --git-path hooks)/pre-push"

# Copy static assets
assets:
	@mkdir -p _site/css
	cp css/*.css _site/css/
	cp profile.jpg apple-touch-icon.png favicon.png _site/

# Build the homepage
pages:
	@mkdir -p _site
	pandoc index.md \
		-o _site/index.html \
		--standalone \
		--template=templates/page.html \
		--css=/css/main.css \
		-f markdown+raw_html

# Build the resume — HTML + PDFs (full and minimal versions)
resume:
	@mkdir -p _site/resume
	pandoc resume/index.md \
		-o _site/resume/index.html \
		--standalone \
		--template=templates/resume.html \
		--css=/css/main.css \
		--css=/css/resume.css \
		-f markdown+raw_html
	pandoc resume/index.md \
		-o _site/resume/resume.pdf \
		--pdf-engine=typst \
		--include-in-header=templates/resume.typ \
		-M title=

# Build all writing posts
writing:
	@mkdir -p _site/writing
	pandoc writing/index.md \
		-o _site/writing/index.html \
		--standalone \
		--template=templates/page.html \
		--css=/css/main.css \
		-f markdown+raw_html
	@for dir in writing/*/; do \
		slug=$$(basename "$$dir"); \
		if [ -f "$$dir/index.md" ]; then \
			mkdir -p "_site/writing/$$slug"; \
			pandoc "$$dir/index.md" \
				-o "_site/writing/$$slug/index.html" \
				--standalone \
				--template=templates/page.html \
				--css=/css/main.css \
				-f markdown+raw_html; \
		fi; \
	done

clean:
	rm -rf _site

serve: clean all
	cd _site && python3 -m http.server 8000
