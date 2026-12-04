.PHONY: test package package-test browser-test
test:
	python3 -m unittest discover -s tests -t . -v
package: test
	python3 packaging/build.py
package-test: package
	sh tools/package_test.sh
browser-test:
	python3 tools/browser_test.py
