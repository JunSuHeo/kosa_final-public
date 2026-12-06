package org.mybatis.jpetstore.acceptance;

import static org.assertj.core.api.Assertions.assertThat;
import static org.springframework.test.web.servlet.request.MockMvcRequestBuilders.get;

import java.util.ArrayList;
import java.util.Collection;
import java.util.List;
import java.util.Map;
import java.util.stream.Collectors;

import javax.sql.DataSource;

import org.junit.jupiter.api.Test;
import org.junit.jupiter.api.extension.ExtendWith;
import org.springframework.beans.factory.annotation.Autowired;
import org.springframework.context.ApplicationContext;
import org.springframework.jdbc.core.JdbcTemplate;
import org.springframework.test.annotation.DirtiesContext;
import org.springframework.test.context.ContextConfiguration;
import org.springframework.test.context.junit.jupiter.SpringExtension;
import org.springframework.test.web.servlet.MockMvc;
import org.springframework.test.web.servlet.setup.MockMvcBuilders;
import org.springframework.web.servlet.view.InternalResourceViewResolver;
import org.mybatis.jpetstore.domain.Product;
import org.mybatis.jpetstore.web.controllers.CatalogController;

/**
 * petstore-01: product search also matches words in the product description, not only the name.
 */
@ExtendWith(SpringExtension.class)
@ContextConfiguration(locations = "file:src/main/webapp/WEB-INF/applicationContext.xml")
@DirtiesContext(classMode = DirtiesContext.ClassMode.AFTER_EACH_TEST_METHOD)
class SearchByDescriptionAcceptanceTest {

  @Autowired
  private ApplicationContext context;

  @Autowired
  private DataSource dataSource;

  private JdbcTemplate jdbc() {
    return new JdbcTemplate(dataSource);
  }

  private MockMvc mvc(Class<?> controllerType) {
    Object controller = context.getAutowireCapableBeanFactory().createBean(controllerType);
    return MockMvcBuilders.standaloneSetup(controller)
        .setViewResolvers(new InternalResourceViewResolver("/WEB-INF/jsp/", ".jsp")).build();
  }

  private List<String> search(String keyword) throws Exception {
    Map<String, Object> model = mvc(CatalogController.class)
        .perform(get("/catalog/searchProducts").param("keyword", keyword)).andReturn().getModelAndView().getModel();
    return productsIn(model).stream().map(Product::getProductId).collect(Collectors.toList());
  }

  @Test
  void findsProductsByWordInDescription() throws Exception {
    // "companion" appears only in the descriptions of Chihuahua and Amazon Parrot, never in a product name
    assertThat(search("companion")).containsOnly("K9-CW-01", "AV-CB-01");
    // "stress" appears only in the description of Finch
    assertThat(search("stress")).containsOnly("AV-SB-02");
  }

  @Test
  void stillFindsProductsByName() throws Exception {
    assertThat(search("retriever")).contains("K9-RT-01", "K9-RT-02");
  }

  @SuppressWarnings("unchecked")
  private static List<Product> productsIn(Map<String, Object> model) {
    Object named = model.get("productList");
    if (isProductList(named)) {
      return new ArrayList<>((Collection<Product>) named);
    }
    for (Object value : model.values()) {
      if (isProductList(value)) {
        return new ArrayList<>((Collection<Product>) value);
      }
    }
    throw new AssertionError("no product list in model: " + model.keySet());
  }

  private static boolean isProductList(Object value) {
    return value instanceof Collection && ((Collection<?>) value).stream().allMatch(Product.class::isInstance);
  }
}
